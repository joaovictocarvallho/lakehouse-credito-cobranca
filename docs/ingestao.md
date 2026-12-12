# Ingestão para a camada bronze

A bronze guarda **cópias fiéis das fontes**, com metadados de linhagem. Nada é corrigido aqui: tipagem, deduplicação e regras de qualidade ficam para a silver.

## Regras da bronze

- **Somente acréscimo:** um arquivo nunca é editado depois de escrito.
- **Partição por data de ingestão:** `ingestion_date=AAAA-MM-DD`, a data lógica da execução (a mesma que o Airflow passará na Etapa 10).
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
