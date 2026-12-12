"""Conexões com o PostgreSQL."""

import psycopg

from lumen.config import obter_configuracao


def conectar(conninfo: str | None = None, **kwargs) -> psycopg.Connection:
    """Abre uma conexão. Sem argumento, usa a configuração do .env."""
    return psycopg.connect(conninfo or obter_configuracao().conninfo(), **kwargs)
