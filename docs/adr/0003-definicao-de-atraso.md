# ADR-0003: Definição de dias de atraso e faixas

**Status:** proposto (aguarda revisão de negócio)
**Data:** 2026-12-12
**Etapa:** 01

## Contexto
Quase todas as perguntas analíticas dependem de "quantos dias de atraso" um contrato tem numa data. Sem uma definição única, a mesma carteira gera números diferentes em cada área.

## Opções consideradas
1. **DPD pela parcela em aberto mais antiga, em dias corridos** — prós: padrão de mercado, simples de explicar; contras: não diferencia um contrato com uma parcela atrasada de outro com cinco.
2. **DPD pela parcela mais recente em atraso** — prós: reflete o comportamento recente; contras: esconde dívidas antigas.
3. **Dias úteis em vez de corridos** — prós: alinhado a compensação bancária; contras: mais complexo e menos comum em relatórios de risco.

## Decisão
Opção 1: dias corridos entre o vencimento da parcela em aberto mais antiga e a data de referência.

- Faixas: `em_dia`, `1-30`, `31-60`, `61-90`, `91-180`, `180+`.
- Contratos em acordo ativo ficam na situação `renegociado`, fora das faixas.
- Contratos sem saldo ficam como `quitado`.
- Pagamentos contam pela **data efetiva de pagamento** (`pago_em`), não pela data em que foram registrados no sistema. Por isso um pagamento que chega atrasado ao sistema pode alterar o atraso de meses já fechados, e os snapshots precisam ser recalculáveis.

## Consequências
- Positivas: definição simples, comparável com relatórios de mercado.
- Negativas e riscos aceitos: snapshots passados mudam quando chegam pagamentos tardios.
- O que faria rever esta decisão: necessidade de alinhar com um regulamento específico de classificação de risco.
