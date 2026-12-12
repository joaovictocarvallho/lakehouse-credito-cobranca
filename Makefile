# Atalhos do projeto. Rode `make help` para listar.
# Requer: uv, Docker e um arquivo .env (copie de .env.example).

SHELL := /bin/bash
-include .env
export

RUN := uv run
DIAS ?= 1
DATA ?=
OPCAO_DATA = $(if $(DATA),--data-execucao $(DATA))

.PHONY: help setup lint format test test-int up down e2e db-migrate db-status db-reset dicionario seed simulate sim-resumo ingest-bcb ingest pipeline clean

help: ## Lista os comandos disponíveis
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

setup: ## Instala dependências e os hooks do pre-commit
	uv sync
	$(RUN) pre-commit install

lint: ## Verifica estilo e formatação
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format: ## Formata o código
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

test: ## Testes unitários (sem banco)
	$(RUN) pytest -m "not integration and not slow"

test-int: ## Testes de integração (precisa do PostgreSQL de pé)
	$(RUN) pytest -m integration

e2e: ## Pipeline de ponta a ponta num banco temporário (precisa do PostgreSQL)
	$(RUN) pytest -m e2e -v

up: ## Sobe o PostgreSQL
	docker compose up -d --wait

down: ## Derruba os containers (mantém o volume)
	docker compose down

db-migrate: ## Aplica as migrações SQL pendentes
	$(RUN) lumen-db migrate

db-status: ## Mostra as migrações aplicadas e pendentes
	$(RUN) lumen-db status

db-reset: ## Apaga e recria os schemas do projeto (CUIDADO: apaga os dados)
	$(RUN) lumen-db reset --sim

dicionario: ## Regera docs/dicionario/banco.md a partir dos comentários do banco
	$(RUN) lumen-db dicionario

seed: db-migrate ## Carrega o histórico simulado até data_bootstrap
	$(RUN) lumen-gerador bootstrap

simulate: ## Avança a operação simulada em DIAS dias (ex.: make simulate DIAS=7)
	$(RUN) lumen-gerador daily --dias $(DIAS)

sim-resumo: ## Mostra os volumes que o gerador vai produzir (sem tocar no banco)
	$(RUN) lumen-gerador resumo

ingest-bcb: ## Extrai as séries do Banco Central para a bronze (padrão: hoje; ou DATA=AAAA-MM-DD)
	$(RUN) lumen-ingestao bcb $(OPCAO_DATA)

ingest: ## Extrai o PostgreSQL para a bronze (padrão: data simulada; ou DATA=AAAA-MM-DD)
	$(RUN) lumen-ingestao postgres $(OPCAO_DATA)

pipeline: simulate ingest ## Simula DIAS dias e ingere (cresce a cada etapa)

clean: ## Remove caches locais
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov
