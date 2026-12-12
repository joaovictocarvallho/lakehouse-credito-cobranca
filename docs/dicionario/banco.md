# Dicionário de dados

> Gerado automaticamente a partir dos comentários do banco (`make dicionario`). Não edite à mão: altere os `COMMENT ON` numa nova migração.

Colunas marcadas como **dado pessoal** são fictícias, mas tratadas como reais (pseudonimizadas ou descartadas na silver).

## Tabelas

- [`core.acao_cobranca`](#coreacao_cobranca): Ações da régua de cobrança. Uma linha por ação executada.
- [`core.acordo`](#coreacordo): Renegociações de dívida de contratos em default. Uma linha por acordo.
- [`core.assessoria`](#coreassessoria): Quem executa ações de cobrança: equipe interna ou assessorias terceirizadas (fictícias).
- [`core.cliente`](#corecliente): Pessoas físicas clientes. Uma linha por cliente; a faixa de score muda com o tempo (fonte do SCD2).
- [`core.contrato`](#corecontrato): Contratos de crédito. Uma linha por contrato.
- [`core.pagamento`](#corepagamento): Pagamentos recebidos. Uma linha por evento do gateway; pode haver duplicidade proposital.
- [`core.parcela`](#coreparcela): Parcelas originais do contrato (Tabela Price). Uma linha por parcela.
- [`core.parcela_acordo`](#coreparcela_acordo): Parcelas de um acordo. Uma linha por parcela do acordo.
- [`core.produto`](#coreproduto): Produtos de crédito oferecidos. Uma linha por produto.
- [`etl.execucoes`](#etlexecucoes): Auditoria: uma linha por passo executado do pipeline.
- [`etl.watermarks`](#etlwatermarks): Até onde cada tabela de cada fonte já foi extraída.
- [`sim.controle`](#simcontrole): Estado do simulador: última data simulada, semente e hash da configuração.

## `core.acao_cobranca`

Ações da régua de cobrança. Uma linha por ação executada.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `acao_id` | `bigint` | não |  | Identificador da ação. |
| `contrato_id` | `bigint` | não |  | Contrato cobrado (core.contrato). |
| `assessoria_id` | `integer` | não |  | Quem executou a ação (core.assessoria). |
| `canal` | `text` | não |  | sms, email, whatsapp, ligacao ou carta. |
| `executada_em` | `timestamp with time zone` | não |  | Momento da ação (UTC), sempre em horário comercial de Brasília. |
| `resultado` | `text` | não |  | entregue, nao_entregue, contato_efetivo, promessa_pagamento ou sem_contato. |
| `custo` | `numeric(10,2)` | não |  | Custo unitário da ação, em reais. |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK ((canal = ANY (ARRAY['sms'::text, 'email'::text, 'whatsapp'::text, 'ligacao'::text, 'carta'::text])))`
- `CHECK ((custo >= (0)::numeric))`
- `CHECK ((resultado = ANY (ARRAY['entregue'::text, 'nao_entregue'::text, 'contato_efetivo'::text, 'promessa_pagamento'::text, 'sem_contato'::text])))`
- `FOREIGN KEY (assessoria_id) REFERENCES core.assessoria(assessoria_id)`
- `FOREIGN KEY (contrato_id) REFERENCES core.contrato(contrato_id)`

## `core.acordo`

Renegociações de dívida de contratos em default. Uma linha por acordo.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `acordo_id` | `bigint` | não |  | Identificador do acordo. |
| `contrato_id` | `bigint` | não |  | Contrato renegociado (core.contrato). |
| `data_acordo` | `date` | não |  | Data de negócio em que o acordo foi firmado. |
| `valor_divida` | `numeric(14,2)` | não |  | Soma das parcelas em aberto incluídas no acordo, em reais. |
| `valor_acordado` | `numeric(14,2)` | não |  | Valor a pagar após o desconto, em reais. |
| `qtd_parcelas` | `smallint` | não |  | Número de parcelas do acordo. |
| `status` | `text` | não |  | ativo, quitado ou quebrado (parcela do acordo atrasou além do limite). |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK (((qtd_parcelas >= 1) AND (qtd_parcelas <= 60)))`
- `CHECK ((status = ANY (ARRAY['ativo'::text, 'quitado'::text, 'quebrado'::text])))`
- `CHECK ((valor_acordado <= valor_divida))`
- `CHECK ((valor_acordado > (0)::numeric))`
- `CHECK ((valor_divida > (0)::numeric))`
- `FOREIGN KEY (contrato_id) REFERENCES core.contrato(contrato_id)`

## `core.assessoria`

Quem executa ações de cobrança: equipe interna ou assessorias terceirizadas (fictícias).

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `assessoria_id` | `integer` | não |  | Identificador da assessoria. |
| `nome` | `text` | não |  | Nome da assessoria (fictício). |
| `tipo` | `text` | não |  | interna ou terceirizada. |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK ((tipo = ANY (ARRAY['interna'::text, 'terceirizada'::text])))`
- `UNIQUE (nome)`

## `core.cliente`

Pessoas físicas clientes. Uma linha por cliente; a faixa de score muda com o tempo (fonte do SCD2).

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `cliente_id` | `bigint` | não |  | Identificador do cliente. |
| `cpf` | `character(11)` | não | **sim** | CPF fictício, 11 dígitos sem máscara. Pseudonimizado na silver. |
| `nome` | `text` | não | **sim** | Nome fictício. Não passa da camada bronze. |
| `data_nascimento` | `date` | não | **sim** | Data de nascimento fictícia. |
| `email` | `text` | sim | **sim** | E-mail no domínio reservado example.com. |
| `telefone` | `text` | sim | **sim** | Telefone fictício. Campo legado sem validação: formatos variam. |
| `uf` | `character(2)` | não |  | Unidade da federação de residência (sigla). |
| `cidade` | `text` | não |  | Cidade de residência. Texto livre: grafias variam (acentos, caixa, espaços). |
| `renda_mensal` | `numeric(12,2)` | sim |  | Renda mensal declarada, em reais. |
| `faixa_score` | `character(1)` | não |  | Faixa de score de crédito atual, de A (menor risco) a E (maior risco). |
| `data_cadastro` | `date` | não |  | Data de negócio do cadastro. |
| `deleted_at` | `timestamp with time zone` | sim |  | Exclusão lógica: preenchido quando o cliente é removido. |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK ((cpf ~ '^[0-9]{11}$'::text))`
- `CHECK ((data_nascimento < data_cadastro))`
- `CHECK ((faixa_score = ANY (ARRAY['A'::bpchar, 'B'::bpchar, 'C'::bpchar, 'D'::bpchar, 'E'::bpchar])))`
- `CHECK ((renda_mensal >= (0)::numeric))`
- `CHECK ((uf ~ '^[A-Z]{2}$'::text))`
- `UNIQUE (cpf)`

## `core.contrato`

Contratos de crédito. Uma linha por contrato.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `contrato_id` | `bigint` | não |  | Identificador do contrato. |
| `cliente_id` | `bigint` | não |  | Cliente titular (core.cliente). |
| `produto_id` | `integer` | não |  | Produto contratado (core.produto). |
| `data_contratacao` | `date` | não |  | Data de negócio da contratação. Define a safra (AAAA-MM). |
| `valor_principal` | `numeric(14,2)` | não |  | Valor emprestado, em reais. |
| `taxa_juros_am` | `numeric(6,4)` | não |  | Taxa de juros ao mês, em fração (0.0350 = 3,5% a.m.). |
| `qtd_parcelas` | `smallint` | não |  | Número de parcelas do contrato. |
| `canal_originacao` | `text` | não |  | Canal de venda: app, site ou parceiro. |
| `status` | `text` | não |  | ativo, quitado, renegociado (em acordo ativo) ou cancelado. |
| `deleted_at` | `timestamp with time zone` | sim |  | Exclusão lógica: preenchido quando o contrato é removido. |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK (((qtd_parcelas >= 1) AND (qtd_parcelas <= 60)))`
- `CHECK ((canal_originacao = ANY (ARRAY['app'::text, 'site'::text, 'parceiro'::text])))`
- `CHECK ((status = ANY (ARRAY['ativo'::text, 'quitado'::text, 'renegociado'::text, 'cancelado'::text])))`
- `CHECK ((taxa_juros_am >= (0)::numeric))`
- `CHECK ((valor_principal > (0)::numeric))`
- `FOREIGN KEY (cliente_id) REFERENCES core.cliente(cliente_id)`
- `FOREIGN KEY (produto_id) REFERENCES core.produto(produto_id)`

## `core.pagamento`

Pagamentos recebidos. Uma linha por evento do gateway; pode haver duplicidade proposital.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `pagamento_id` | `bigint` | não |  | Identificador interno do pagamento. |
| `parcela_id` | `bigint` | sim |  | Parcela original paga (core.parcela). Nulo se for parcela de acordo. |
| `parcela_acordo_id` | `bigint` | sim |  | Parcela de acordo paga (core.parcela_acordo). Nulo se for parcela original. |
| `id_transacao_gateway` | `text` | não |  | Id da transação no gateway. NÃO é único: reenvios geram duplicatas, deduplicadas na silver. |
| `pago_em` | `timestamp with time zone` | não |  | Momento efetivo do pagamento (UTC). Pode ser anterior ao registro no sistema. |
| `valor` | `numeric(14,2)` | não |  | Valor pago, em reais. |
| `meio` | `text` | não |  | pix, boleto ou debito. |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK ((meio = ANY (ARRAY['pix'::text, 'boleto'::text, 'debito'::text])))`
- `CHECK ((num_nonnulls(parcela_id, parcela_acordo_id) = 1))`
- `CHECK ((valor > (0)::numeric))`
- `FOREIGN KEY (parcela_acordo_id) REFERENCES core.parcela_acordo(parcela_acordo_id)`
- `FOREIGN KEY (parcela_id) REFERENCES core.parcela(parcela_id)`

## `core.parcela`

Parcelas originais do contrato (Tabela Price). Uma linha por parcela.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `parcela_id` | `bigint` | não |  | Identificador da parcela. |
| `contrato_id` | `bigint` | não |  | Contrato da parcela (core.contrato). |
| `numero` | `smallint` | não |  | Número da parcela no contrato, a partir de 1. |
| `data_vencimento` | `date` | não |  | Vencimento, sempre em dia útil. |
| `valor_parcela` | `numeric(14,2)` | não |  | Valor da parcela, em reais, sem juros de mora. |
| `status` | `text` | não |  | aberta, paga ou renegociada (incluída num acordo). |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK ((numero >= 1))`
- `CHECK ((status = ANY (ARRAY['aberta'::text, 'paga'::text, 'renegociada'::text])))`
- `CHECK ((valor_parcela > (0)::numeric))`
- `FOREIGN KEY (contrato_id) REFERENCES core.contrato(contrato_id)`
- `UNIQUE (contrato_id, numero)`

## `core.parcela_acordo`

Parcelas de um acordo. Uma linha por parcela do acordo.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `parcela_acordo_id` | `bigint` | não |  | Identificador da parcela do acordo. |
| `acordo_id` | `bigint` | não |  | Acordo da parcela (core.acordo). |
| `numero` | `smallint` | não |  | Número da parcela no acordo, a partir de 1. |
| `data_vencimento` | `date` | não |  | Vencimento da parcela do acordo, em dia útil. |
| `valor` | `numeric(14,2)` | não |  | Valor da parcela do acordo, em reais. |
| `status` | `text` | não |  | aberta, paga ou cancelada (acordo quebrado). |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK ((numero >= 1))`
- `CHECK ((status = ANY (ARRAY['aberta'::text, 'paga'::text, 'cancelada'::text])))`
- `CHECK ((valor > (0)::numeric))`
- `FOREIGN KEY (acordo_id) REFERENCES core.acordo(acordo_id)`
- `UNIQUE (acordo_id, numero)`

## `core.produto`

Produtos de crédito oferecidos. Uma linha por produto.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `produto_id` | `integer` | não |  | Identificador do produto. |
| `nome` | `text` | não |  | Nome comercial do produto. |
| `tipo` | `text` | não |  | Família do produto: emprestimo_pessoal, parcelamento ou antecipacao. |
| `created_at` | `timestamp with time zone` | não |  | Momento em que a linha foi inserida no sistema (relógio do banco, UTC). |
| `updated_at` | `timestamp with time zone` | não |  | Momento da última alteração, mantido por trigger. Base da ingestão incremental. |

Restrições:

- `CHECK ((tipo = ANY (ARRAY['emprestimo_pessoal'::text, 'parcelamento'::text, 'antecipacao'::text])))`
- `UNIQUE (nome)`

## `etl.execucoes`

Auditoria: uma linha por passo executado do pipeline.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `execucao_id` | `bigint` | não |  | Identificador da linha de auditoria. |
| `run_id` | `text` | não |  | Identificador da execução do pipeline. |
| `passo` | `text` | não |  | Passo do pipeline (ex.: ingestao_bronze). |
| `entidade` | `text` | não |  | Tabela ou série processada. |
| `data_execucao` | `date` | não |  | Data lógica da execução. |
| `inicio` | `timestamp with time zone` | não |  | Início do passo (UTC). |
| `fim` | `timestamp with time zone` | sim |  | Fim do passo (UTC). |
| `status` | `text` | não |  | sucesso, sem_dados, pulado ou falha. |
| `linhas_lidas` | `integer` | sim |  | Linhas lidas da fonte. |
| `linhas_gravadas` | `integer` | sim |  | Linhas gravadas no destino. |
| `wm_inicio` | `timestamp with time zone` | sim |  | Limite inferior usado na extração (watermark menos a janela de segurança). |
| `wm_fim` | `timestamp with time zone` | sim |  | Limite superior usado na extração. |
| `arquivo` | `text` | sim |  | Arquivo gravado na bronze, se houver. |
| `mensagem` | `text` | sim |  | Detalhe ou mensagem de erro. |

Restrições:

- `CHECK ((status = ANY (ARRAY['sucesso'::text, 'sem_dados'::text, 'pulado'::text, 'falha'::text])))`

## `etl.watermarks`

Até onde cada tabela de cada fonte já foi extraída.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `fonte` | `text` | não |  | Fonte de dados (ex.: postgres). |
| `tabela` | `text` | não |  | Tabela da fonte. |
| `valor` | `timestamp with time zone` | não |  | Maior updated_at já extraído com segurança (limite superior da última execução). |
| `atualizado_em` | `timestamp with time zone` | não |  | Momento em que o watermark avançou. |

## `sim.controle`

Estado do simulador: última data simulada, semente e hash da configuração.

| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |
| --- | --- | --- | --- | --- |
| `chave` | `text` | não |  | Nome do parâmetro de controle. |
| `valor` | `text` | não |  | Valor do parâmetro, em texto. |
| `atualizado_em` | `timestamp with time zone` | não |  | Momento da última alteração. |
