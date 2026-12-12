# Glossário de métricas

**Status:** proposta da Etapa 1, aguardando revisão. Escrever a fórmula antes de codificar evita que o número "mude" conforme quem calcula.

**Critério de qualidade de uma definição:** duas pessoas que leiam a definição calculariam exatamente o mesmo número.

## Conceitos de base

| Termo | Definição proposta | Grão |
| --- | --- | --- |
| Parcela em aberto | Parcela com status `aberta` na data de referência. Parcelas `renegociada` não contam | Parcela × data |
| Dias de atraso (DPD) | Dias corridos entre o vencimento da parcela em aberto **mais antiga** e a data de referência; 0 se nenhuma parcela em aberto venceu. Ver [ADR-0003](adr/0003-definicao-de-atraso.md) | Contrato × data |
| Faixa de atraso | `em_dia` (0), `1-30`, `31-60`, `61-90`, `91-180`, `180+` | Contrato × data |
| Situações fora das faixas | `quitado` (sem saldo) e `renegociado` (em acordo ativo) | Contrato × data |
| Saldo devedor | Soma dos valores das parcelas em aberto (vencidas e a vencer), sem juros de mora | Contrato × data |
| Saldo vencido | Soma dos valores das parcelas em aberto já vencidas | Contrato × data |
| MOB (months on book) | Meses completos entre a contratação e a data de referência | Contrato × mês |
| Safra | Mês de contratação (`AAAA-MM`) | Contrato |

## Métricas

| Métrica | Fórmula proposta | Grão | Exemplo numérico |
| --- | --- | --- | --- |
| Distribuição por faixa | Contratos (e saldo devedor) em cada faixa ÷ total da carteira ativa no fim do mês | Mês × faixa | 800 de 10.000 contratos em `1-30` → 8% |
| Over 30 @ MOB 3 | Contratos da safra com DPD > 30 no fim do MOB 3 ÷ contratos da safra | Safra | 45 de 1.000 → 4,5% |
| Over 90 @ MOB 6 | Igual, com DPD > 90 no fim do MOB 6 | Safra | 30 de 1.000 → 3,0% |
| FPD30 | Contratos cuja **primeira** parcela chegou a DPD > 30 ÷ contratos com a primeira parcela vencida há mais de 30 dias | Safra, produto, canal, faixa de score na concessão | 25 de 900 → 2,8% |
| Roll rate | Contratos na faixa A no fim do mês t que estão na situação B no fim de t+1 ÷ contratos na faixa A em t | Mês × faixa origem × situação destino | De 400 em `1-30`, 120 foram para `31-60` → 30% |
| Taxa de contato | Ações com resultado `entregue`, `contato_efetivo` ou `promessa_pagamento` ÷ ações realizadas | Canal × mês | 900 de 1.000 SMS → 90% |
| Taxa de pagamento pós-ação | Ações seguidas de pagamento do mesmo contrato em até 7 dias ÷ ações com contato | Canal × faixa de atraso | 220 de 900 → 24,4% |
| Custo por real recuperado | Custo das ações ÷ valor dos pagamentos atribuídos ao canal | Canal × assessoria × mês | R$ 800 ÷ R$ 40.000 → R$ 0,02 |
| Taxa de quebra de acordo | Acordos com parcela do acordo atrasada mais de 30 dias ÷ acordos firmados há mais de 30 dias | Mês do acordo × faixa de desconto × qtd. de parcelas | 18 de 100 → 18% |
| Recuperação em N dias | Valor pago até N dias após a parcela vencer sem pagamento ÷ valor das parcelas que venceram sem pagamento | Coorte (mês de entrada em atraso) | R$ 60 mil de R$ 200 mil em 30 dias → 30% |

## Decisões propostas (pontos que estavam em aberto)

- **Saldo ou quantidade?** As métricas de carteira e de safra são publicadas nas duas versões; roll rate, só por quantidade.
- **N do FPD e da quebra de acordo:** 30 dias.
- **Roll rate:** além das faixas, os destinos `quitado` e `renegociado` entram como situações, para que as linhas somem 100%.
- **Atribuição de pagamento a canal:** último toque. O pagamento é atribuído à última ação com contato no mesmo contrato nos 7 dias anteriores; sem ação, fica como "espontâneo".
- **Censura:** safras que ainda não atingiram o MOB analisado na data de referência ficam fora do cálculo e são sinalizadas.
