# Arquitetura

A arquitetura é um **lakehouse medalhão em lote**: PostgreSQL e a API do Banco Central são as fontes; Python faz a ingestão para a bronze; PySpark e Delta Lake produzem a silver; dbt sobre DuckDB constrói a gold, que é o próprio Data Warehouse dimensional. Airflow orquestra tudo, e qualidade e observabilidade atravessam todas as camadas.

## Diagrama (versão local)

```mermaid
flowchart LR
  subgraph Fontes
    GEN[Gerador sintético<br/>Python + Faker] --> PG[(PostgreSQL<br/>OLTP)]
    API[API do Banco Central<br/>SGS: Selic, IPCA]
  end
  subgraph Ingestao[Ingestão - Python]
    EXT[Extrator incremental<br/>watermark em updated_at]
    EXA[Extrator da API<br/>retry + payload bruto]
  end
  subgraph Lake[Data Lake - disco local ou S3]
    BR[(Bronze<br/>bruto e imutável)]
    SV[(Silver<br/>Delta, limpo e conformado)]
    QT[(Quarentena)]
  end
  subgraph DW[Gold = Data Warehouse]
    DUCK[(DuckDB<br/>estrela + marts via dbt)]
  end
  subgraph Consumo
    DASH[Dashboard Streamlit]
    SQLA[Consultas SQL e notebooks]
  end
  PG --> EXT --> BR
  API --> EXA --> BR
  BR -->|PySpark| SV
  BR -->|registros inválidos| QT
  SV -->|dbt| DUCK
  DUCK --> DASH
  DUCK --> SQLA
  AF[[Airflow]] -.orquestra.-> EXT & EXA & SV & DUCK
  OBS[[Auditoria de execuções<br/>logs e testes de qualidade]] -.monitora.-> BR & SV & DUCK
```

**Por que a gold é o DuckDB:** em vez de manter uma gold em arquivos e outra cópia no warehouse, a gold é materializada uma única vez pelo dbt. Isso reduz duplicação e deixa a modelagem dimensional inteira em SQL versionado.

## Fluxo dos dados

1. **Operação simulada:** o gerador avança um dia de negócio e grava inserts e updates no PostgreSQL.
2. **Extração incremental:** o extrator lê só as linhas com `updated_at` maior que o último *watermark* e grava Parquet na bronze, com colunas de metadados (`_run_id`, `_ingested_at`, `_source`).
3. **Fonte externa:** o extrator da API grava o JSON bruto da resposta na bronze, sem alterar nada.
4. **Silver:** jobs PySpark tipam, padronizam, deduplicam, pseudonimizam e aplicam regras de qualidade. O que passa entra via `MERGE` em tabelas Delta; o que falha vai para a quarentena com o motivo.
5. **Gold/DW:** o dbt lê a silver, cria dimensões (com histórico SCD2), fatos e snapshots mensais e roda os testes.
6. **Marts:** o dbt agrega os fatos em tabelas prontas para cada pergunta analítica.
7. **Consumo:** dashboard e consultas SQL leem o DuckDB em modo somente leitura.
8. **Observabilidade:** cada passo registra linhas lidas, gravadas e rejeitadas, duração e status numa tabela de execuções.

## Sequência de uma execução diária

```mermaid
sequenceDiagram
  participant AF as Airflow
  participant GEN as Gerador
  participant PG as PostgreSQL
  participant ING as Ingestão
  participant BR as Bronze
  participant SP as PySpark
  participant SV as Silver
  participant DBT as dbt + DuckDB
  participant AUD as Auditoria
  AF->>GEN: simular o dia D
  GEN->>PG: inserts e updates em transação
  AF->>ING: extrair desde o último watermark
  ING->>PG: SELECT ... WHERE updated_at > watermark
  ING->>BR: grava Parquet + metadados
  ING->>AUD: linhas lidas e novo watermark
  AF->>SP: processar bronze para silver
  SP->>SV: MERGE + quarentena
  SP->>AUD: linhas válidas e rejeitadas
  AF->>DBT: dbt build (modelos e testes)
  DBT->>AUD: resultado dos testes e freshness
```

## Organização do Data Lake

| Camada | Conteúdo | Formato | Particionamento | Regras |
| --- | --- | --- | --- | --- |
| Bronze | Cópia fiel da origem + metadados de ingestão | Parquet (Postgres) e JSON (API) | `ingestion_date=AAAA-MM-DD` | Somente acréscimo; nunca editar; permite reprocessar tudo |
| Silver | Dados limpos, tipados, deduplicados, pseudonimizados | Delta Lake | Só tabelas grandes (ex.: `parcela` por `ano_mes_vencimento`) | Esquema explícito; `MERGE` por chave; regras de qualidade |
| Quarentena | Registros rejeitados + motivo + `_run_id` | Delta Lake | Por data de execução | Revisada e reprocessada manualmente |
| Gold (DW) | Dimensões, fatos, snapshots e marts | Tabelas DuckDB | — | Construída e testada pelo dbt |
| Controle | Watermarks, execuções, resultados de qualidade | Tabelas no schema `etl` | — | Escritas por todos os passos |

```text
data/                          # fora do Git
├── lake/
│   ├── bronze/
│   │   ├── postgres/contrato/ingestion_date=2026-12-12/<run_id>.parquet
│   │   └── bcb_sgs/selic/ingestion_date=2026-12-12/<run_id>.json
│   ├── silver/
│   │   ├── cliente/            # tabela Delta (_delta_log/)
│   │   └── parcela/ano_mes_vencimento=2026-12/
│   └── quarantine/parcela/
└── warehouse/
    └── lumen.duckdb
```

## Versão local e versão em nuvem

| Componente | Local (gratuito) | AWS | Alternativa de baixo custo |
| --- | --- | --- | --- |
| Banco OLTP | PostgreSQL em Docker | RDS for PostgreSQL | Neon ou Supabase |
| Data Lake | Pasta local | S3 | Databricks Free Edition |
| Processamento | PySpark em modo local | Glue ou EMR Serverless | Databricks Free Edition |
| Formato de tabela | Delta Lake | Delta ou Iceberg | Delta no Databricks |
| Data Warehouse | DuckDB + dbt | Redshift Serverless ou Athena + dbt | BigQuery sandbox + dbt |
| Orquestração | Airflow em Docker | MWAA ou Step Functions | GitHub Actions agendado |
| Segredos | `.env` local | Secrets Manager | Segredos do GitHub |
| Observabilidade | Logs + tabela de execuções | CloudWatch | Logs do Actions |
| Infraestrutura | Docker Compose | Terraform | Terraform |

Custos e camadas gratuitas mudam com frequência: conferir preços e configurar alerta de orçamento antes de criar qualquer recurso pago.

## Trade-offs

- **Spark para pouco volume.** Um milhão de parcelas cabe em pandas ou DuckDB. O Spark é usado porque o mercado pede e porque o mesmo código escala sem reescrita.
- **Delta em vez de Parquet puro.** Parquet não tem transações nem `MERGE`. Delta adiciona log de transações, `MERGE`, *time travel* e imposição de esquema.
- **DuckDB como DW.** Colunar, rápido em agregações, embutido e lê Delta e Parquet. A limitação é aceitar um único processo escritor por vez.
- **Airflow é pesado localmente.** Pede cerca de 4 GB de RAM livres; entra só na Etapa 10.
- **Watermark não captura exclusões.** Por isso o OLTP usa exclusão lógica; CDC com Debezium fica como extensão.
- **Lote, não tempo real.** Para cobrança, D+1 atende a maioria das decisões; streaming é extensão.
