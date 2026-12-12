# ADR-0001: Ambiente de desenvolvimento e ferramentas de base

**Status:** aceito
**Data:** 2026-12-12
**Etapa:** 00

## Contexto
O projeto será desenvolvido num notebook Windows e precisa rodar PostgreSQL, Spark e Airflow localmente, além de ser reproduzível por qualquer pessoa que clone o repositório.

## Opções consideradas
1. **Windows nativo** — prós: nada para instalar além das ferramentas; contras: Spark exige `winutils` e `HADOOP_HOME`, scripts quebram com CRLF.
2. **WSL2 (Ubuntu) + Docker Desktop** — prós: ambiente igual ao de servidores Linux e ao CI; contras: exige configurar memória do WSL.
3. **Gerenciador de dependências:** pip + venv, Poetry ou uv.

## Decisão
- WSL2 (Ubuntu) + Docker Desktop. O projeto fica na pasta home do Linux, não em `/mnt/c`.
- Python 3.12, fixado em `.python-version`.
- `uv` para dependências, com `uv.lock` versionado.
- ruff para lint e formatação; pre-commit com detecção de segredos (gitleaks).
- GitHub Actions para CI e Dependabot para atualizações.

## Consequências
- Positivas: um clone novo roda com `make setup`; o CI usa exatamente o mesmo lockfile.
- Negativas e riscos aceitos: o WSL consome memória; limitar em `.wslconfig`.
- O que faria rever esta decisão: incompatibilidade do Spark ou do Airflow com Python 3.12.
