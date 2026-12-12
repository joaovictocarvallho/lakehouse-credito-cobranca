# Atalhos do projeto. Rode `make help` para listar.
# Requer: uv, Docker e um arquivo .env (copie de .env.example).

SHELL := /bin/bash
-include .env
export

RUN := uv run

.PHONY: help setup lint format test test-int up down db-migrate db-status db-reset clean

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

clean: ## Remove caches locais
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov
