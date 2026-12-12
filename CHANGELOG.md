# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versões seguem [SemVer](https://semver.org/lang/pt-BR/).

## [Não lançado]

### Corrigido
- Gerador: régua interrompida pelo fim do horizonte simulado era tratada como default, inflando a inadimplência dos últimos meses (de 20,9% para 14,6% de parcelas em aberto em nov/2027).
- Ingestão: a data de execução padrão passa a ser a data de negócio simulada, e não o relógio da máquina; tabelas de carga completa não recebem watermark ao repetir um `run_id`.
- Regra QR-009 compara com a data de negócio, não com o horário da ingestão.
- Nomes das assessorias fictícias trocados por nomes claramente inventados.
- Leituras de controle (migrações e simulador) deixavam uma transação implícita aberta, transformando transações seguintes em savepoints.

### Adicionado
- Etapa 0: estrutura do repositório, `pyproject.toml` com uv, `Makefile`, `docker-compose.yml` com PostgreSQL 16, pre-commit, CI no GitHub Actions, Dependabot, modelos de issue, PR, ADR e diário.
- Etapa 1 (proposta): priorização MoSCoW, matriz pergunta x dados, glossário com fórmulas, ADR-0003 e `config/simulacao.yaml`.
- Etapa 2: esquema OLTP no PostgreSQL (9 tabelas, constraints, índices, triggers de `updated_at`), schema `sim`, views operacionais, aplicador de migrações com checksum (`lumen-db`) e testes de integração.
- Etapa 3: gerador de dados sintéticos determinístico (`lumen-gerador bootstrap | daily | resumo`), com régua de cobrança, acordos, mudança de score e sujeira controlada; testes de determinismo, invariantes e de equivalência entre banco e linha do tempo.
- Etapa 4: extrator das séries do Banco Central (SGS) para a bronze, com retry, timeout, janelas de 10 anos, gravação atômica e metadados; testes com respostas simuladas.
- Etapa 5: ingestão incremental do PostgreSQL para Parquet na bronze, com watermark, janela de segurança, cursor de servidor, gravação atômica, recuperação de watermark e auditoria em `etl.execucoes`.
- Dicionário de dados gerado dos comentários do banco (migração V005, `make dicionario`), com teste que impede o arquivo de ficar desatualizado.
- Teste de ponta a ponta pelos comandos reais (migrate, bootstrap, daily, ingestão) num banco exclusivo; `make e2e`.
- ADR-0004 (proposto): versões de Spark, Delta Lake, PyDeequ e Java para as Etapas 6 e 7.
- Catálogo de regras de qualidade proposto (17 regras, 6 dimensões) em `config/regras_qualidade.yaml` e `docs/05-qualidade-de-dados.md`, com teste de coerência com o gerador.
- Documentação de escopo, arquitetura, glossário e plano de etapas.
