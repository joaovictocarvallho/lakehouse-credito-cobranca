"""O catálogo de qualidade é coerente com o gerador e com a documentação."""

import re

import pytest
import yaml

from lumen.config import RAIZ_PROJETO
from lumen.generator.linha_do_tempo import TABELAS
from lumen.generator.parametros import carregar_parametros

CATALOGO = RAIZ_PROJETO / "config" / "regras_qualidade.yaml"
DOC = RAIZ_PROJETO / "docs" / "05-qualidade-de-dados.md"


@pytest.fixture(scope="module")
def catalogo() -> dict:
    return yaml.safe_load(CATALOGO.read_text(encoding="utf-8"))


def test_ids_unicos_e_no_formato(catalogo):
    ids = [r["id"] for r in catalogo["regras"]]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"QR-\d{3}", i) for i in ids)


def test_campos_obrigatorios_e_dominios(catalogo):
    for regra in catalogo["regras"]:
        assert regra["tabela"] in (*TABELAS, "*"), regra["id"]
        assert regra["dimensao"] in catalogo["dimensoes"], regra["id"]
        assert regra["severidade"] in {"bloqueante", "alerta"}, regra["id"]
        assert ("expressao" in regra) != ("verificacao" in regra), regra["id"]
        if regra["severidade"] == "bloqueante":
            assert "limiar_pct" in regra, regra["id"]


def test_toda_dimensao_tem_regra(catalogo):
    usadas = {r["dimensao"] for r in catalogo["regras"]}
    assert usadas == set(catalogo["dimensoes"])


def test_todo_problema_injetado_e_coberto(catalogo):
    injetados = set(carregar_parametros().sujeira)
    cobertos = {s for r in catalogo["regras"] for s in r.get("cobre_sujeira", [])}
    assert injetados <= cobertos, f"sem regra: {injetados - cobertos}"


def test_documentacao_lista_todas_as_regras(catalogo):
    texto = DOC.read_text(encoding="utf-8")
    faltando = [r["id"] for r in catalogo["regras"] if f"| {r['id']} |" not in texto]
    assert faltando == []
