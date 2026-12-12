# Glossário de métricas

Definições propostas, a serem refinadas e congeladas na Etapa 1. Escrever a fórmula antes de codificar evita que o número "mude" conforme quem calcula.

**Critério de qualidade de uma definição:** duas pessoas que leiam a definição calculariam exatamente o mesmo número.

| Métrica | Definição proposta | Grão |
| --- | --- | --- |
| Dias de atraso (DPD) | Dias corridos entre o vencimento da parcela mais antiga em aberto e a data de referência | Contrato × data |
| Faixa de atraso | Agrupamento do DPD: 0, 1–30, 31–60, 61–90, 91–180, 180+ | Contrato × data |
| MOB (months on book) | Meses completos desde a contratação | Contrato × mês |
| Safra | Mês de contratação | Contrato |
| Over N @ MOB M | Saldo (ou quantidade) de contratos da safra com DPD > N no MOB M, dividido pelo total da safra | Safra × MOB |
| FPD | Contratos cuja primeira parcela passou de N dias de atraso (ex.: 30), divididos pelos contratos com primeira parcela vencida | Safra, produto |
| Roll rate | Fração dos contratos na faixa A no mês t que estão na faixa B no mês t+1 | Faixa × faixa × mês |
| Taxa de contato | Ações com contato efetivo com o devedor ÷ ações realizadas | Canal × período |
| Taxa de pagamento pós-ação | Contratos com pagamento em até 7 dias após a ação ÷ contratos acionados | Canal × faixa |
| Taxa de quebra de acordo | Acordos com parcela do acordo atrasada mais de N dias ÷ acordos firmados | Mês do acordo |
| Custo por real recuperado | Custo das ações ÷ valor recebido atribuído ao canal | Canal × mês |
| Recuperação em N dias | Valor pago até N dias após entrar em atraso ÷ saldo vencido na entrada | Coorte de entrada |

## Pontos em aberto para a Etapa 1

- [ ] Métricas por saldo, por quantidade ou ambas?
- [ ] Valor de N no FPD e na quebra de acordo.
- [ ] Como tratar contratos quitados ou renegociados no roll rate (faixa de destino própria?).
- [ ] Regra de atribuição de um pagamento a um canal de cobrança.
- [ ] Tratamento de safras recentes que ainda não atingiram o MOB analisado (censura).
