"""O dicionário de dados versionado precisa refletir o banco."""

import psycopg
import pytest

from lumen.db.cli import CAMINHO_DICIONARIO
from lumen.db.dicionario import colunas_sem_comentario, gerar_markdown, ler_catalogo

pytestmark = pytest.mark.integration


def test_toda_coluna_tem_descricao(banco_migrado: str):
    with psycopg.connect(banco_migrado) as conn:
        assert colunas_sem_comentario(ler_catalogo(conn)) == []


def test_colunas_de_dado_pessoal_estao_marcadas(banco_migrado: str):
    with psycopg.connect(banco_migrado) as conn:
        cliente = next(t for t in ler_catalogo(conn) if t.nome == "cliente")
    pii = {c.nome for c in cliente.colunas if c.pii}
    assert {"cpf", "nome", "email", "telefone", "data_nascimento"} <= pii


def test_arquivo_versionado_esta_atualizado(banco_migrado: str):
    with psycopg.connect(banco_migrado) as conn:
        gerado = gerar_markdown(ler_catalogo(conn))
    assert CAMINHO_DICIONARIO.read_text(encoding="utf-8") == gerado, (
        "docs/dicionario/banco.md está desatualizado: rode `make dicionario` e faça commit"
    )
