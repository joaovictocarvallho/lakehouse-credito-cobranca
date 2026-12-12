# Lakehouse de Crédito e Cobrança

> Plataforma de dados de ponta a ponta para uma fintech fictícia de crédito digital.
> **Todos os dados são sintéticos.** Os padrões encontrados refletem as regras do gerador, não o mercado real.

**Status:** Etapas 0 a 5 implementadas e em revisão (PRs #1 a #6); Etapa 1 aguarda revisão de negócio. Veja o [plano de etapas](docs/plano-de-etapas.md).

## O problema

A *Lumen Crédito* (empresa fictícia) concede empréstimo pessoal e parcelamento digital pagos via Pix e boleto. Ela não sabe, de forma confiável e diária, quanto da carteira está atrasando, quais safras pioram e quais ações de cobrança recuperam dinheiro com menor custo. Os dados vivem no banco transacional, os relatórios são planilhas e cada área calcula "inadimplência" de um jeito.

**Objetivo:** entregar, todo dia até as 8h, uma base analítica única, testada e documentada, com definições oficiais de métricas de crédito e cobrança.

Detalhes em [docs/01-negocio-e-escopo.md](docs/01-negocio-e-escopo.md).

## Perguntas que o projeto vai responder

1. Qual o percentual da carteira em cada faixa de atraso, mês a mês?
2. Qual o Over 30 no MOB 3 e o Over 90 no MOB 6 de cada safra?
3. Qual a taxa de FPD por produto, canal de originação e faixa de score?
4. Qual a matriz de roll rate mensal entre faixas de atraso?
5. Qual canal de cobrança tem maior taxa de contato e de pagamento em até 7 dias?
6. Qual o custo de cobrança por real recuperado, por canal e por assessoria?
7. Qual a taxa de quebra de acordos e como ela varia com desconto e número de parcelas?
8. Quanto do saldo vencido é recuperado em 30, 60 e 90 dias?
9. A variação da Selic acompanha alguma mudança na inadimplência das safras? (exploratória)
10. O pipeline rodou hoje, com quantas linhas, quantas rejeitadas e com que atualidade?

As definições de cada métrica estão no [glossário](docs/glossario.md).

## Arquitetura planejada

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
  subgraph Lake[Data Lake]
    BR[(Bronze<br/>bruto e imutável)]
    SV[(Silver<br/>Delta, limpo e conformado)]
    QT[(Quarentena)]
  end
  subgraph DW[Gold = Data Warehouse]
    DUCK[(DuckDB<br/>estrela + marts via dbt)]
  end
  subgraph Consumo
    DASH[Dashboard Streamlit]
    SQLA[Consultas SQL]
  end
  PG --> EXT --> BR
  API --> EXA --> BR
  BR -->|PySpark| SV
  BR -->|registros inválidos| QT
  SV -->|dbt| DUCK
  DUCK --> DASH
  DUCK --> SQLA
  AF[[Airflow]] -.orquestra.-> EXT & EXA & SV & DUCK
```

Detalhes, organização do lake e versão em nuvem em [docs/02-arquitetura.md](docs/02-arquitetura.md).

## Stack planejada

| Função | Tecnologia | Por quê |
| --- | --- | --- |
| Banco transacional (OLTP) | PostgreSQL | Tipos ricos, constraints e triggers; muito pedido no mercado |
| Gerador de dados | Python + Faker | Dados plausíveis, reprodutíveis e sem nenhum dado real |
| Ingestão | Python (psycopg, pyarrow, requests) | Controle total do incremental e do esquema |
| Processamento | PySpark + Delta Lake | Processamento distribuído com `MERGE`, ACID e *time travel* |
| Qualidade | Regras próprias + PyDeequ | Regras explícitas, quarentena e métricas de qualidade |
| Data Warehouse | DuckDB + dbt | Modelagem dimensional em SQL versionado, testado e documentado |
| Orquestração | Apache Airflow | Agendamento, dependências, retries e backfill |
| Testes e CI | pytest, chispa, GitHub Actions | Nenhuma mudança quebra o pipeline sem ser percebida |
| Consumo | Streamlit | Dashboard simples sobre o DW |

## Roadmap

| Etapa | Entrega | Status |
| --- | --- | --- |
| 0 | Ambiente, repositório e fundações | Em revisão |
| 1 | Problema de negócio, escopo e métricas | Proposta em revisão |
| 2 | Modelagem OLTP e banco transacional | Em revisão |
| 3 | Gerador de dados sintéticos | Em revisão |
| 4 | Fonte pública: API do Banco Central | Em revisão |
| 5 | Ingestão para a bronze | Em revisão |
| 6 | Bronze para silver com PySpark e Delta | Pendente |
| 7 | Qualidade de dados e quarentena | Pendente |
| 8 | Data Warehouse dimensional com dbt + DuckDB | Pendente |
| 9 | Marts e consultas analíticas | Pendente |
| 10 | Orquestração e observabilidade | Pendente |
| 11 | Testes automatizados e CI consolidado | Pendente |
| 12 | Consumo, documentação final e apresentação | Pendente |

## Como executar

Pré-requisitos: WSL2 (Ubuntu) ou Linux, Docker, Git e [uv](https://docs.astral.sh/uv/). Veja o motivo das escolhas em [ADR-0001](docs/adr/0001-ambiente-e-ferramentas.md).

```bash
git clone https://github.com/joaovictocarvallho/lakehouse-credito-cobranca.git
cd lakehouse-credito-cobranca
cp .env.example .env        # edite a senha do PostgreSQL
make setup                  # dependências + hooks do pre-commit
make lint test              # verificações locais
make up                     # sobe o PostgreSQL em Docker
make seed                   # migrações + histórico simulado até 2026-11-30
make pipeline DIAS=7        # simula 7 dias e ingere na bronze
make ingest-bcb             # séries do Banco Central (precisa de internet)
make test-int               # testes de integração (usa o PostgreSQL)
make help                   # lista todos os comandos
```

## Documentação

- [Negócio e escopo](docs/01-negocio-e-escopo.md)
- [Arquitetura](docs/02-arquitetura.md)
- [Glossário de métricas](docs/glossario.md)
- [Modelagem OLTP](docs/03-modelagem-oltp.md)
- [Dicionário de dados](docs/dicionario/banco.md)
- [Dados sintéticos](docs/dados-sinteticos.md)
- [Ingestão para a bronze](docs/ingestao.md)
- [Qualidade de dados (proposta)](docs/05-qualidade-de-dados.md)
- [Decisões (ADRs)](docs/adr/)
- [Plano de etapas](docs/plano-de-etapas.md)

## Privacidade

Nenhum dado real de clientes ou de empresas é usado. Mesmo assim, o projeto trata os dados sintéticos como se fossem reais: CPF pseudonimizado, nome removido após a camada bronze e segredos fora do repositório. Detalhes em [docs/01-negocio-e-escopo.md](docs/01-negocio-e-escopo.md#privacidade-segurança-e-conformidade).

## Autor

João Victor — [GitHub](https://github.com/joaovictocarvallho) · [Site](https://joaovictocarvallho.github.io)
