# Plano de etapas

São 13 etapas, ordenadas por dependência. Cada uma termina com um entregável verificável, uma entrada no diário de desenvolvimento e uma *release* no GitHub. Testes não esperam a Etapa 11: cada etapa entrega os seus.

```mermaid
flowchart LR
  E0[0 Ambiente] --> E1[1 Problema e métricas]
  E1 --> E2[2 OLTP]
  E2 --> E3[3 Gerador]
  E1 --> E4[4 API BCB]
  E3 --> E5[5 Ingestão bronze]
  E4 --> E5
  E5 --> E6[6 Silver com Spark]
  E6 --> E7[7 Qualidade]
  E7 --> E8[8 DW com dbt]
  E8 --> E9[9 Marts e SQL]
  E8 --> E10[10 Orquestração]
  E9 --> E11[11 CI consolidado]
  E10 --> E11
  E11 --> E12[12 Consumo e apresentação]
```

| Etapa | Nome | Depende de | Estimativa |
| --- | --- | --- | --- |
| 0 | Ambiente, repositório e fundações | — | 6–8 h |
| 1 | Problema de negócio, escopo e métricas | 0 | 4–6 h |
| 2 | Modelagem OLTP e banco transacional | 1 | 8–10 h |
| 3 | Gerador de dados sintéticos | 2 | 12–16 h |
| 4 | Fonte pública: API do Banco Central | 1 | 4–6 h |
| 5 | Ingestão para a bronze | 3, 4 | 8–10 h |
| 6 | Bronze para silver com PySpark e Delta | 5 | 14–18 h |
| 7 | Qualidade de dados e quarentena | 6 | 8–10 h |
| 8 | Data Warehouse dimensional com dbt + DuckDB | 7 | 14–18 h |
| 9 | Marts e consultas analíticas | 8 | 8–10 h |
| 10 | Orquestração e observabilidade | 8 | 10–14 h |
| 11 | Testes automatizados e CI consolidado | 9, 10 | 6–8 h |
| 12 | Consumo, documentação final e apresentação | 11 | 8–10 h |

Estimativas grosseiras, para planejamento.

## Etapa 0 — Ambiente, repositório e fundações

**Objetivo:** repositório versionado e reprodutível, com verificação automática mínima, antes de qualquer dado.

- [ ] WSL2 (Ubuntu), Docker Desktop, Git, Python 3.11 ou 3.12, Java 17 e `uv` instalados
- [ ] Repositório com licença, `.gitignore` e `.gitattributes`
- [ ] `pyproject.toml`, `Makefile` e `docker-compose.yml` com PostgreSQL
- [ ] ruff, pre-commit (com detecção de segredos) e primeiro workflow de CI
- [ ] Milestones M0 a M12 e issues das Etapas 0 e 1

**Critério de conclusão:** um clone novo roda `make setup && make lint && make test` seguindo só o README, em menos de 15 minutos.

## Etapa 1 — Problema de negócio, escopo e métricas

**Objetivo:** definir o que a plataforma responde antes de construí-la.

- [ ] Documento de negócio e glossário revisados
- [ ] Fórmula, grão, filtros e um exemplo numérico para cada métrica
- [ ] Matriz "pergunta × dados necessários"
- [ ] Perguntas priorizadas com MoSCoW
- [ ] Parâmetros do gerador em `config/simulacao.yaml`

**Critério de conclusão:** duas pessoas que leiam a definição de "Over 30 @ MOB 3" calculariam o mesmo número.

## Etapa 2 — Modelagem OLTP e banco transacional

**Objetivo:** PostgreSQL normalizado (3FN) que simula o sistema de origem.

- [ ] Modelos conceitual e lógico em Mermaid
- [ ] DDL físico versionado em `sql/migrations/`, com PKs, FKs, `CHECK`, índices e trigger de `updated_at`
- [ ] Views operacionais e dicionário de dados gerado dos comentários do banco (produtos e assessorias são inseridos pelo gerador)
- [ ] Testes de integração das constraints

**Critério de conclusão:** um banco vazio recebe o esquema completo com um comando, e os testes provam as regras de integridade.

## Etapa 3 — Gerador de dados sintéticos

**Objetivo:** popular o OLTP com dados plausíveis e reprodutíveis, com 24 meses de histórico e operação diária.

- [ ] Regras de comportamento (atraso por score, efeito das ações de cobrança, acordos e quebras)
- [ ] Modos `bootstrap` e `daily --date`
- [ ] Problemas de qualidade injetados de forma controlada (duplicidade de gateway, grafias de cidade, pagamento atrasado)
- [ ] Testes de determinismo e de invariantes

**Critério de conclusão:** a mesma semente gera exatamente os mesmos dados.

## Etapa 4 — Fonte pública: API do Banco Central

**Objetivo:** ingerir séries do SGS com retry, timeout e payload bruto na bronze.

- [ ] Extrator com `requests` + `tenacity`
- [ ] Testes com respostas simuladas (sem internet no CI)

**Critério de conclusão:** com a API fora do ar, o extrator tenta de novo e falha com mensagem clara, sem arquivo parcial.

## Etapa 5 — Ingestão para a bronze

**Objetivo:** extração incremental do PostgreSQL, idempotente e auditável.

- [ ] Tabelas de controle (`etl.watermarks`, `etl.execucoes`)
- [ ] Extrator genérico configurado por YAML, com janela de segurança
- [ ] Parquet particionado por `ingestion_date` com metadados de linhagem
- [ ] Testes de idempotência

**Critério de conclusão:** as linhas novas na bronze batem com o que o gerador reportou.

## Etapa 6 — Bronze para silver com PySpark e Delta

**Objetivo:** tabelas limpas, tipadas, deduplicadas e pseudonimizadas.

- [ ] Esquemas explícitos, padronização e deduplicação por chave
- [ ] Pseudonimização do CPF e remoção do nome
- [ ] `MERGE` em tabelas Delta
- [ ] Testes com `chispa`

**Critério de conclusão:** reprocessar a mesma partição duas vezes deixa a silver idêntica.

## Etapa 7 — Qualidade de dados e quarentena

**Objetivo:** detectar e isolar dados ruins com regras explícitas.

- [ ] Catálogo de regras (uma ou mais por dimensão de qualidade)
- [ ] Motor mínimo próprio e, em seguida, as mesmas regras com PyDeequ
- [ ] Quarentena e tabela de resultados

**Critério de conclusão:** todos os problemas injetados na Etapa 3 são detectados e explicados.

## Etapa 8 — Data Warehouse dimensional com dbt + DuckDB

**Objetivo:** modelo estrela com SCD2, snapshot mensal da carteira, testes e linhagem.

- [ ] Staging, dimensões, fatos e snapshot de cliente (SCD2)
- [ ] `fato_posicao_mensal` validada à mão com três contratos de exemplo
- [ ] Testes genéricos e de reconciliação
- [ ] Documentação do dbt

**Critério de conclusão:** `dbt build` verde e reconciliação silver × DW sem diferenças.

## Etapa 9 — Marts e consultas analíticas

**Objetivo:** responder às perguntas da Etapa 1 com SQL claro e reconciliado.

- [ ] Marts de safra, roll rate, eficácia de cobrança, acordos e recuperação
- [ ] Uma consulta por pergunta, com resultado e interpretação

**Critério de conclusão:** cada pergunta prioritária tem uma resposta reproduzível com um comando.

## Etapa 10 — Orquestração e observabilidade

**Objetivo:** pipeline ponta a ponta agendado, reprocessável e visível.

- [ ] DAG diária no Airflow usando a data lógica
- [ ] Backfill de sete dias
- [ ] Logs estruturados, freshness e alerta de falha

**Critério de conclusão:** apagar silver e gold e rodar o backfill reproduz exatamente os mesmos resultados.

## Etapa 11 — Testes automatizados e CI consolidado

**Objetivo:** nenhuma mudança quebra o pipeline sem ser percebida.

- [ ] Testes unitários, de integração e ponta a ponta separados
- [ ] CI com jobs de lint, unitários, Spark, integração (Postgres) e dbt
- [ ] Proteção da branch `main`

**Critério de conclusão:** um PR que quebra uma transformação de propósito é barrado.

## Etapa 12 — Consumo, documentação final e apresentação

**Objetivo:** projeto compreensível em 5 minutos para recrutadores e em 30 para engenheiros.

- [ ] Dashboard Streamlit
- [ ] README final e documentação do dbt publicada
- [ ] Vídeo de demonstração e release `v1.0.0`

**Critério de conclusão:** alguém de fora entende o problema, vê a arquitetura e roda o projeto só com o README.

## Estudo de apoio (carreira de Engenharia de Dados da Alura)

| Etapa | Cursos para fazer antes ou junto |
| --- | --- |
| 0 | DevOps: repositórios no GitHub; Containers e Docker |
| 1 | Introdução à Engenharia de Dados; Governança (conceitos e ciclo de vida) |
| 2 | Cursos de SQL do nível Base; Do SQL ANSI ao Mundo Real com MySQL |
| 3 | Cursos de Python do nível Base; Pipeline de dados com Python e OO |
| 4 | Python e APIs: biblioteca Requests |
| 5 | Arquiteturas de Dados Modernas (módulo de Data Lake) |
| 6 | Sem curso na carreira até o momento: documentação oficial do Spark e do Delta Lake |
| 7 | Governança: qualidade com Pydeequ; metadados |
| 8 | MySQL para Modelagem Multidimensional e Data Warehousing |
| 9 | Do SQL ANSI ao Mundo Real; Modelagem Multidimensional (CTEs, janelas, KPIs) |
| 10 | Orquestração de Pipelines com Apache Airflow |
| 11 | DevOps: repositórios no GitHub (Actions) |

## Extensões após a v1.0.0

- Versão no Databricks Free Edition
- Ingestão serverless na AWS (Lambda, S3, Step Functions)
- Infraestrutura como código com Terraform
- Streaming de eventos de pagamento (Kafka + Spark Structured Streaming)
- CDC com Debezium
- Eventos da régua de cobrança em MongoDB como fonte semiestruturada
- Modelo de propensão a pagamento sobre a camada gold
