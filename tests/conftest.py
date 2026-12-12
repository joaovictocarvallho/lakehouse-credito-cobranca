"""Fixtures compartilhadas.

Testes de integração criam um banco temporário no PostgreSQL configurado
(variáveis PG* ou .env), aplicam as migrações e apagam o banco no fim.
Se o servidor não estiver acessível, os testes são pulados localmente;
no CI (LUMEN_EXIGIR_PG=1) a falta do banco vira erro.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
import pytest

from lumen.config import obter_configuracao
from lumen.db.migrate import aplicar_migracoes


@contextmanager
def _banco_temporario() -> Iterator[str]:
    """Cria um banco vazio e devolve sua string de conexão; apaga no fim."""
    cfg = obter_configuracao()
    nome_banco = f"lumen_teste_{uuid.uuid4().hex[:8]}"
    try:
        admin = psycopg.connect(cfg.conninfo(), autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as erro:
        if os.environ.get("LUMEN_EXIGIR_PG") == "1":
            raise
        pytest.skip(f"PostgreSQL indisponível: {erro}")
    with admin:
        admin.execute(f'CREATE DATABASE "{nome_banco}"')
    try:
        yield cfg.conninfo(dbname=nome_banco)
    finally:
        with psycopg.connect(cfg.conninfo(), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{nome_banco}" WITH (FORCE)')


@pytest.fixture(scope="session")
def conninfo_teste() -> Iterator[str]:
    """Banco compartilhado pelos testes de integração da sessão."""
    with _banco_temporario() as conninfo:
        yield conninfo


@pytest.fixture
def banco_exclusivo() -> Iterator[str]:
    """Banco vazio só para um teste (ex.: ponta a ponta)."""
    with _banco_temporario() as conninfo:
        yield conninfo


@pytest.fixture(scope="session")
def banco_migrado(conninfo_teste: str) -> str:
    """Banco temporário com todas as migrações aplicadas."""
    with psycopg.connect(conninfo_teste) as conn:
        aplicar_migracoes(conn)
    return conninfo_teste


@pytest.fixture
def conn(banco_migrado: str) -> Iterator[psycopg.Connection]:
    """Conexão cujas alterações são desfeitas ao fim de cada teste."""
    with psycopg.connect(banco_migrado) as conexao:
        yield conexao
        conexao.rollback()
