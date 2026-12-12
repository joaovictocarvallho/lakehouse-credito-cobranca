# Dados sintéticos

Todos os dados do projeto são gerados por um simulador determinístico. **Nenhum dado real é usado.** Os padrões que aparecerem nas análises são consequência das regras abaixo, não descobertas sobre o mercado.

- **Código:** [`src/lumen/generator/`](../src/lumen/generator/)
- **Parâmetros:** [`config/simulacao.yaml`](../config/simulacao.yaml)
- **Comandos:** `make sim-resumo` · `make seed` · `make simulate DIAS=7`

## Como funciona

O gerador monta uma **linha do tempo** de toda a vida da empresa fictícia, de `data_inicio_historico` até `data_bootstrap + dias_futuros`. Para cada linha de cada tabela, ele guarda:

- a **data de registro**: quando a linha passa a existir no sistema;
- as **mudanças**: datas em que campos mudam (uma parcela que vira `paga`, um contrato que vira `renegociado`).

A carga no banco materializa essa linha do tempo:

```mermaid
flowchart LR
  CFG[config/simulacao.yaml] --> SIM[Simulador<br/>semente fixa]
  SIM --> LT[Linha do tempo<br/>registros + mudanças]
  LT -->|bootstrap: COPY até data_bootstrap| PG[(PostgreSQL)]
  LT -->|daily: inserts e UPDATEs do dia| PG
  PG --> CTRL[sim.controle<br/>ultima_data, hash_config]
```

- `bootstrap` copia o estado de tudo o que existia até `data_bootstrap`.
- `daily` avança dia a dia, numa transação por dia: insere as linhas registradas naquele dia e aplica os `UPDATE`s daquele dia. Os `UPDATE`s disparam o trigger de `updated_at`, que é o que a ingestão incremental (Etapa 5) usa.
- Rodar `daily` para uma data já aplicada não faz nada (idempotente).
- Se `config/simulacao.yaml` mudar depois do bootstrap, o `daily` recusa continuar: o hash da configuração fica em `sim.controle`.

## Determinismo

Cada cliente usa um gerador aleatório próprio, derivado da semente e do seu id. A mesma semente e a mesma configuração geram exatamente os mesmos dados, o que o teste `test_mesma_semente_gera_os_mesmos_dados` verifica comparando um hash de tudo. As versões das bibliotecas estão travadas no `uv.lock`; atualizar o Faker pode mudar os nomes gerados.

## Regras de comportamento

| Regra | Como é simulada |
| --- | --- |
| Entrada de clientes | Datas de cadastro ao longo do horizonte, com mais clientes no fim (empresa em crescimento) |
| Faixa de score | Sorteada pelos pesos da config; muda uma faixa para cima ou para baixo com 4% de chance ao mês |
| Contratos | 1 a 3 por cliente, com 60 a 400 dias entre eles; produto e canal de originação sorteados por peso |
| Parcelas | Tabela Price; vencimento mensal, empurrado para o próximo dia útil (feriados nacionais) |
| Risco | Probabilidades da faixa de score **na data da contratação** × fator do produto × fator do canal |
| Parcela em dia | Paga entre 5 dias antes e o dia do vencimento |
| Parcela em atraso | Entra na régua; cada ação com contato pode levar a pagamento em até 7 dias, com chance que depende do canal |
| Default | O contrato para de pagar a partir de uma parcela (sorteio de `p_default` ou régua esgotada sem pagamento) |
| Régua de cobrança | SMS (D+1), e-mail (D+3), WhatsApp (D+5), ligação interna (D+10), carta (D+30) e ligação terceirizada a cada 15 dias de D+45 a D+180, em horário comercial |
| Acordos | Após 60 dias de default, 12% de chance ao mês por até 12 meses; desconto cresce com o tempo de default (teto de 60%) |
| Quebra de acordo | Chance maior com mais parcelas e menor com mais desconto; a quebra devolve as parcelas originais para `aberta` |
| Quitação | Contrato vira `quitado` quando a última parcela (ou a última parcela do acordo) é paga |

Não modelado de propósito: juros de mora e multa, pagamento parcial, efeito da Selic sobre a inadimplência (a pergunta 9 fica exploratória), cancelamento de contrato.

## Problemas de qualidade injetados

São tratados nas Etapas 6 e 7. As taxas ficam em `sujeira` na config.

| Problema | Onde aparece | Como deve ser tratado |
| --- | --- | --- |
| Pagamento duplicado pelo gateway | Duas linhas em `core.pagamento` com o mesmo `id_transacao_gateway` | Deduplicar na silver e alertar |
| Pagamento registrado com atraso | `created_at` dias depois de `pago_em` | Usar `pago_em` nas métricas; snapshots recalculáveis |
| Grafias de cidade | `Sao Paulo`, `SÃO PAULO`, ` são paulo` | Padronizar na silver |
| Telefone mal formatado | Só dígitos, dígito faltando, formato internacional | Normalizar ou marcar como inválido |

## Dados pessoais fictícios

- **CPF:** gerado aleatoriamente com dígitos verificadores válidos, para testar validações. Não corresponde intencionalmente a ninguém.
- **E-mail:** sempre no domínio reservado `example.com` (RFC 2606), que nunca pertence a uma pessoa.
- **Nome e telefone:** aleatórios (Faker `pt_BR`).
- **Cidade:** cidades reais, usadas só como local de residência fictício.

Mesmo sendo fictícios, esses campos são tratados como dados pessoais: o CPF é pseudonimizado e o nome é descartado na camada silver.

## Volumes com a configuração padrão

`make sim-resumo` mostra os volumes da configuração atual. Com 5.000 clientes, a geração leva poucos segundos e o bootstrap cria por volta de 3 mil clientes, 4 mil contratos e 43 mil parcelas; o horizonte completo chega a cerca de 74 mil parcelas. Para testar o Spark com mais volume, aumente `volume.clientes`.

## IDs

Os IDs são atribuídos pelo simulador (as colunas usam `GENERATED BY DEFAULT AS IDENTITY`). Depois de cada carga, as sequências são ajustadas ao maior id, para que inserções manuais não colidam.
