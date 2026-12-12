# Negócio e escopo

## Contexto

A *Lumen Crédito* (empresa fictícia) concede empréstimo pessoal e parcelamento digital pagos via Pix e boleto. Hoje ela não sabe, de forma confiável e diária, quanto da carteira está atrasando, quais safras pioram e quais ações de cobrança recuperam dinheiro com menor custo. Os dados vivem no banco transacional, os relatórios são planilhas e cada área calcula "inadimplência" de um jeito.

**Objetivo da plataforma:** entregar, todo dia até as 8h, uma base analítica única, testada e documentada, com definições oficiais de métricas de crédito e cobrança.

## Perfis de usuários

| Perfil | O que precisa | Como consome |
| --- | --- | --- |
| Analista de cobrança | Priorizar contratos, medir a régua por canal e faixa de atraso | Dashboard e consultas SQL nos marts |
| Gestor(a) de crédito e risco | Acompanhar safras, FPD e roll rate para ajustar a política de concessão | Dashboard de safras |
| Finanças (FP&A) | Saldo vencido, recuperação e custo de cobrança por mês | Marts mensais e exportação |
| Cientista de dados | Histórico limpo e confiável para modelos de propensão a pagamento | Tabelas silver e gold |
| Compliance e segurança | Garantia de que dados pessoais estão protegidos e auditáveis | Documentação, linhagem e logs |
| Engenharia de dados | Saber se o pipeline rodou, com qual qualidade e onde falhou | Tabela de execuções e alertas |

## Perguntas analíticas

1. Qual o percentual da carteira em cada faixa de atraso (em dia, 1–30, 31–60, 61–90, 91–180, mais de 180 dias), mês a mês?
2. Qual o Over 30 no MOB 3 e o Over 90 no MOB 6 de cada safra mensal de contratação?
3. Qual a taxa de FPD (first payment default) por produto, canal de originação e faixa de score?
4. Qual a matriz de roll rate mensal: que fração dos contratos em cada faixa piora, se mantém ou melhora no mês seguinte?
5. Qual canal de cobrança (SMS, e-mail, WhatsApp, ligação, carta) tem maior taxa de contato e de pagamento em até 7 dias após a ação, por faixa de atraso?
6. Qual o custo de cobrança por real recuperado, por canal e por assessoria?
7. Qual a taxa de quebra de acordos e como ela varia com o desconto concedido e o número de parcelas?
8. Quanto do saldo vencido foi recuperado em 30, 60 e 90 dias após entrar em atraso?
9. A variação da Selic acompanha alguma mudança na inadimplência das safras? (análise exploratória, sem pretensão causal)
10. **Pergunta operacional:** o pipeline rodou hoje, com quantas linhas, quantas rejeitadas e há quanto tempo cada tabela foi atualizada?

As definições formais das métricas estão em [glossario.md](glossario.md).

### Priorização (MoSCoW) — proposta para revisão

| Prioridade | Perguntas | Critério |
| --- | --- | --- |
| **Must** (MVP) | 1, 2, 3, 4, 5, 10 | Respondidas só com o modelo mínimo (contratos, parcelas, pagamentos, ações) e centrais para crédito e cobrança |
| **Should** | 6, 7, 8 | Exigem regras extras (atribuição de pagamento a canal, acordos, coortes de recuperação) |
| **Could** | 9 | Depende de fonte externa e é só exploratória |
| **Won't** (agora) | Tempo real, modelos de ML | Fora do escopo do MVP; ver extensões no plano |

### Matriz pergunta × dados necessários

| Pergunta | cliente | contrato | parcela | pagamento | ação de cobrança | acordo | API BCB | controle ETL |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1. Faixas de atraso | | X | X | X | | X | | |
| 2. Over N @ MOB M por safra | | X | X | X | | X | | |
| 3. FPD por produto, canal e score | X (SCD2) | X | X | X | | | | |
| 4. Roll rate | | X | X | X | | X | | |
| 5. Eficácia por canal | | X | X | X | X | | | |
| 6. Custo por real recuperado | | X | | X | X | | | |
| 7. Quebra de acordos | | X | | X | | X | | |
| 8. Recuperação em 30/60/90 dias | | X | X | X | | X | | |
| 9. Selic × inadimplência | | X | X | X | | | X | |
| 10. Saúde do pipeline | | | | | | | | X |

A pergunta 3 exige a faixa de score **na data da concessão**, por isso a dimensão de cliente precisa guardar histórico (SCD tipo 2). Os parâmetros que o gerador usará para produzir esses dados estão em [`config/simulacao.yaml`](../config/simulacao.yaml).

## Escopo

**Dentro do escopo (essencial):**

- processamento em lote diário;
- dados sintéticos e públicos;
- Data Lake local em camadas (bronze, silver, gold);
- Data Warehouse dimensional;
- testes, CI, orquestração e observabilidade básica;
- dashboard simples.

**Fora do escopo (ou extensão futura):**

- streaming em tempo real;
- modelos de machine learning;
- provisão contábil regulatória;
- autenticação e múltiplos usuários;
- uso de qualquer dado real.

## Dados

- **Sintéticos (fonte principal):** um gerador em Python cria clientes, contratos, parcelas, pagamentos, ações de cobrança e acordos. Ele simula 24 meses de histórico e depois avança dia a dia. Volume de partida sugerido: 50 mil clientes, 80 mil contratos e cerca de 1 milhão de parcelas, ajustável por parâmetro.
- **Públicos:** séries do Sistema Gerenciador de Séries Temporais (SGS) do Banco Central, como Selic e IPCA. Os códigos das séries serão confirmados no portal do BCB antes do uso. Feriados nacionais virão da biblioteca Python `holidays`.
- **Limitação importante:** todo padrão encontrado nos dados sintéticos é consequência das regras do gerador. As análises demonstram a engenharia, não descobertas sobre o mundo real.

## Privacidade, segurança e conformidade

- **Nenhum dado real.** Nenhum dado de empresas ou de clientes reais é usado, nem anonimizado.
- **O sintético é tratado como se fosse real.** CPF e nome fictícios continuam sendo tratados como dados pessoais: o CPF é pseudonimizado na silver (hash com *salt* secreto) e o nome não passa da bronze. Isso demonstra os princípios de finalidade, necessidade e minimização da LGPD (Lei 13.709/2018).
- **Segredos fora do Git.** Senhas e *salt* ficam em `.env`, que não é versionado.
- **Contexto regulatório, citado só como contexto:** sigilo bancário (LC 105/2001), política de segurança cibernética de instituições financeiras (Resolução CMN 4.893/2021) e vedação de cobrança constrangedora (CDC, art. 42). O projeto **não** certifica conformidade e não é aconselhamento jurídico.
- **Na versão em nuvem:** privilégio mínimo (IAM), criptografia em repouso e buckets privados.

## Decisões já tomadas

| Data | Decisão | Motivo |
| --- | --- | --- |
| 2026-12-12 | Domínio: crédito e cobrança de uma fintech fictícia | Conhecimento prévio do domínio permite perguntas realistas |
| 2026-12-12 | Banco transacional: PostgreSQL | Tipos mais ricos (como `TIMESTAMPTZ`), constraints e triggers; muito pedido nas vagas. MySQL também atenderia |
| 2026-12-12 | Dados 100% sintéticos + fontes públicas | Elimina risco de exposição de dados pessoais ou confidenciais |

Decisões futuras serão registradas como ADRs em `docs/adr/`.
