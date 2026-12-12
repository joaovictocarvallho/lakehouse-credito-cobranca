"""Aplicador de migrações SQL versionadas.

Cada arquivo `sql/migrations/VNNN__descricao.sql` é aplicado uma única vez,
em ordem, dentro de uma transação. O registro fica em `meta.migracoes`,
com o checksum do arquivo: se um arquivo já aplicado for alterado, o
aplicador recusa continuar (migração aplicada não se edita; cria-se outra).
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import psycopg

from lumen.config import RAIZ_PROJETO

log = logging.getLogger(__name__)

DIRETORIO_PADRAO = RAIZ_PROJETO / "sql" / "migrations"
PADRAO_NOME = re.compile(r"^V(?P<versao>\d{3})__(?P<nome>[a-z0-9_]+)\.sql$")
SCHEMAS_DO_PROJETO = ("core", "sim", "etl", "meta")


class ErroMigracao(RuntimeError):
    """Problema que impede aplicar as migrações com segurança."""


@dataclass(frozen=True)
class Migracao:
    versao: int
    nome: str
    caminho: Path

    @property
    def sql(self) -> str:
        return self.caminho.read_text(encoding="utf-8")

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.caminho.read_bytes()).hexdigest()


def listar_migracoes(diretorio: Path = DIRETORIO_PADRAO) -> list[Migracao]:
    """Lista os arquivos de migração em ordem de versão, validando os nomes."""
    migracoes = []
    for caminho in sorted(diretorio.glob("*.sql")):
        casamento = PADRAO_NOME.match(caminho.name)
        if not casamento:
            raise ErroMigracao(f"Nome de migração inválido: {caminho.name}")
        migracoes.append(
            Migracao(int(casamento["versao"]), casamento["nome"], caminho),
        )
    versoes = [m.versao for m in migracoes]
    if len(versoes) != len(set(versoes)):
        raise ErroMigracao(f"Versões repetidas em {diretorio}")
    return sorted(migracoes, key=lambda m: m.versao)


def _garantir_tabela_controle(conn: psycopg.Connection) -> None:
    conn.execute("CREATE SCHEMA IF NOT EXISTS meta")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS meta.migracoes (
          versao      INT PRIMARY KEY,
          nome        TEXT NOT NULL,
          checksum    TEXT NOT NULL,
          aplicada_em TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )


def migracoes_aplicadas(conn: psycopg.Connection) -> dict[int, str]:
    """Retorna {versao: checksum} das migrações já aplicadas."""
    with conn.transaction():
        _garantir_tabela_controle(conn)
        linhas = conn.execute("SELECT versao, checksum FROM meta.migracoes").fetchall()
    return dict(linhas)


def aplicar_migracoes(
    conn: psycopg.Connection, diretorio: Path = DIRETORIO_PADRAO
) -> list[Migracao]:
    """Aplica as migrações pendentes e devolve as que foram aplicadas agora."""
    aplicadas = migracoes_aplicadas(conn)
    novas: list[Migracao] = []
    for migracao in listar_migracoes(diretorio):
        if migracao.versao in aplicadas:
            if aplicadas[migracao.versao] != migracao.checksum:
                raise ErroMigracao(
                    f"V{migracao.versao:03d} foi alterada depois de aplicada. "
                    "Crie uma nova migração em vez de editar a antiga."
                )
            continue
        log.info("Aplicando V%03d__%s", migracao.versao, migracao.nome)
        with conn.transaction():
            conn.execute(migracao.sql)
            conn.execute(
                "INSERT INTO meta.migracoes (versao, nome, checksum) VALUES (%s, %s, %s)",
                (migracao.versao, migracao.nome, migracao.checksum),
            )
        novas.append(migracao)
    return novas


def resetar(conn: psycopg.Connection) -> None:
    """Apaga todos os schemas do projeto. Use só em ambiente local."""
    with conn.transaction():
        for schema in SCHEMAS_DO_PROJETO:
            conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
