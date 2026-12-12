# Ingestão para a camada bronze

A bronze guarda **cópias fiéis das fontes**, com metadados de linhagem. Nada é corrigido aqui: tipagem, deduplicação e regras de qualidade ficam para a silver.

## Regras da bronze

- **Somente acréscimo:** um arquivo nunca é editado depois de escrito.
- **Partição por data de ingestão:** `ingestion_date=AAAA-MM-DD`, a data lógica da execução (a mesma que o Airflow passará na Etapa 10). Na ingestão do PostgreSQL, o padrão é a **data de negócio simulada** (`sim.data_atual()`), não o relógio da máquina: os dados e a partição falam da mesma data.
- **Um arquivo por execução (`run_id`):** repetir uma execução com o mesmo `run_id` não duplica dados.
- **Gravação atômica:** escreve num arquivo temporário e renomeia; um leitor nunca vê um arquivo pela metade.

Código comum: [`src/lumen/ingestion/bronze.py`](../src/lumen/ingestion/bronze.py).

## Fonte externa: API do Banco Central (Etapa 4)

| Item | Valor |
| --- | --- |
| Serviço | BCData/SGS, interface JSON |
| Endereço | `https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados?formato=json&dataInicial=dd/MM/aaaa&dataFinal=dd/MM/aaaa` |
| Séries | Meta Selic (432, diária, % a.a.) e IPCA (433, mensal; **confirmar o código no portal**) |
| Limite da API | Consultas por período limitadas a 10 anos |
| Licença | Open Data Commons Open Database License (ODbL), conforme o portal de dados abertos do BCB |
| Configuração | [`config/fontes.yaml`](../config/fontes.yaml) |
| Código | [`src/lumen/ingestion/bcb_sgs.py`](../src/lumen/ingestion/bcb_sgs.py) |

```text
data/lake/bronze/bcb_sgs/selic_meta/ingestion_date=2026-12-12/
├── 20261212T110000Z_a1b2c3_01.json        # payload bruto, exatamente como veio
└── 20261212T110000Z_a1b2c3_01.meta.json   # url, parâmetros, status, bytes, sha256, registros
```

### Comportamento

| Situação | O que o extrator faz |
| --- | --- |
| Execução diária | Relê os últimos 45 dias (`janela_reextracao_dias`) para capturar revisões da série |
| Carga histórica (`--desde`) | Divide o período em janelas de até 10 anos |
| Erro de rede, timeout, HTTP 429 ou 5xx | Tenta de novo até 3 vezes, com espera exponencial |
| HTTP 404 | Trata como "sem valores no período"; não grava arquivo |
| Resposta que não é JSON | Falha com `ErroPayload` e não grava nada |
| Campos diferentes de `data` e `valor` | Grava (a bronze é bruta), mas registra um aviso de mudança de esquema |
| Mesmo `run_id` de novo | Não chama a API; o arquivo já existe |

A janela de reextração faz execuções consecutivas se sobreporem. Isso é proposital: a silver deduplica por `(serie, data)`, ficando com a ingestão mais recente.

### Como rodar

```bash
make ingest-bcb                                  # data de execução = hoje
make ingest-bcb DATA=2026-11-30                  # data lógica específica
uv run lumen-ingestao bcb --desde 2024-12-01     # carga histórica do horizonte simulado
```

Os testes ([`tests/unit/test_bcb_sgs.py`](../tests/unit/test_bcb_sgs.py)) simulam a API com a biblioteca `responses`, então rodam sem internet, inclusive no CI.

## Banco transacional: extração incremental (Etapa 5)

| Item | Valor |
| --- | --- |
| Configuração | [`config/ingestao.yaml`](../config/ingestao.yaml) |
| Código | [`src/lumen/ingestion/postgres_incremental.py`](../src/lumen/ingestion/postgres_incremental.py) |
| Controle | `etl.watermarks` (até onde cada tabela foi lida) e `etl.execucoes` (auditoria de cada passo) |
| Formato | Parquet com compressão zstd, tipado a partir do `information_schema` |

```text
data/lake/bronze/postgres/parcela/ingestion_date=2026-12-07/20261212T164919Z_364044.parquet
```

### Algoritmo

```mermaid
sequenceDiagram
  participant ING as Extrator
  participant PG as PostgreSQL
  participant BR as Bronze
  ING->>PG: lê watermark salvo e now() (limite superior)
  ING->>PG: SELECT ... WHERE updated_at > watermark - janela AND updated_at <= limite
  PG-->>ING: linhas em lotes (cursor de servidor)
  ING->>BR: grava Parquet temporário e renomeia (atômico)
  ING->>PG: avança watermark + registra execução (mesma transação)
```

1. O **limite superior** é o `now()` da própria transação de leitura. Isso deixa a extração consistente: tudo o que ela vê tem `updated_at` até esse instante.
2. A **janela de segurança** (`LUMEN_INGESTAO_LOOKBACK_MIN`, padrão 10 min) relê alguns minutos antes do watermark, para não perder linhas de transações que ainda estavam abertas na execução anterior. Isso gera repetições de propósito, resolvidas na silver: é o padrão "pelo menos uma vez + deduplicação".
3. O **watermark só avança depois** que o arquivo foi gravado. Se o processo cair entre os dois passos, repetir o mesmo `run_id` encontra o arquivo e recupera o watermark gravado nos metadados do próprio Parquet (`lumen.wm_fim`).
4. Tabelas de domínio (`produto`, `assessoria`) usam **carga completa**.

### Tipos

| PostgreSQL | Parquet |
| --- | --- |
| `numeric(p,s)` | `decimal128(p,s)`; dinheiro nunca vira float |
| `timestamptz` | `timestamp[us, tz=UTC]` |
| `date` | `date32` |
| `bigint`, `integer`, `smallint` | `int64`, `int32`, `int16` |
| `text`, `char` | `string` |

Colunas de linhagem acrescentadas: `_run_id`, `_ingested_at`, `_source`, `_data_execucao`.

### Limitações conhecidas

- **Exclusões físicas não são capturadas.** O OLTP usa exclusão lógica (`deleted_at`) por isso; CDC com Debezium é extensão.
- **Relógio do banco.** O watermark compara horários do próprio PostgreSQL, então diferenças de relógio entre máquinas não afetam a extração.
- **Transação aberta.** A ingestão recusa uma conexão com transação pendente, porque precisa controlar a própria transação de leitura.

### Como rodar

```bash
make ingest                         # data de execução = data simulada
make pipeline DIAS=1                # simula um dia e ingere
uv run lumen-ingestao postgres --tabela parcela --tabela pagamento
```

A tabela `etl.execucoes` responde à pergunta operacional 10 ("o pipeline rodou hoje, com quantas linhas?"):

```sql
SELECT entidade, status, linhas_lidas, fim - inicio AS duracao
FROM etl.execucoes
WHERE run_id = (SELECT run_id FROM etl.execucoes ORDER BY inicio DESC LIMIT 1)
ORDER BY entidade;
```
