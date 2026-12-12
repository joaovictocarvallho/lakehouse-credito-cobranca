"""A carga no banco reproduz exatamente a linha do tempo (Etapa 3)."""

from __future__ import annotations

import dataclasses
from datetime import timedelta

import psycopg
import pytest
from psycopg import sql

from lumen.db.migrate import aplicar_migracoes, resetar
from lumen.generator.carga import ErroCarga, avancar_ate, carregar_bootstrap, ultima_data
from lumen.generator.linha_do_tempo import CHAVES, COLUNAS, TABELAS
from lumen.generator.parametros import carregar_parametros
from lumen.generator.simulador import gerar_linha_do_tempo

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def cenario():
    parametros = dataclasses.replace(carregar_parametros(), clientes=300)
    return parametros, gerar_linha_do_tempo(parametros)


@pytest.fixture
def banco_limpo(banco_migrado: str):
    with psycopg.connect(banco_migrado) as conn:
        resetar(conn)
        aplicar_migracoes(conn)
        yield conn


def _comparar_com_banco(conn, ld, dia):
    for tabela in TABELAS:
        colunas = COLUNAS[tabela]
        consulta = sql.SQL("SELECT {} FROM core.{} ORDER BY {}").format(
            sql.SQL(", ").join(map(sql.Identifier, colunas)),
            sql.Identifier(tabela),
            sql.Identifier(CHAVES[tabela]),
        )
        no_banco = [tuple(linha) for linha in conn.execute(consulta).fetchall()]
        esperado = [tuple(e[c] for c in colunas) for e in ld.linhas_ate(tabela, dia)]
        assert no_banco == esperado, f"{tabela} diverge em {dia}"


def test_bootstrap_e_operacao_diaria_reproduzem_a_linha_do_tempo(banco_limpo, cenario):
    parametros, ld = cenario
    carregar_bootstrap(banco_limpo, ld, parametros)
    _comparar_com_banco(banco_limpo, ld, parametros.data_bootstrap)

    alvo = parametros.data_bootstrap + timedelta(days=10)
    resumo = avancar_ate(banco_limpo, ld, parametros, alvo)
    assert len(resumo.dias) == 10
    assert sum(resumo.updates.values()) > 0  # a operação diária gera updates, não só inserts
    _comparar_com_banco(banco_limpo, ld, alvo)
    assert ultima_data(banco_limpo) == alvo


def test_operacao_diaria_e_idempotente(banco_limpo, cenario):
    parametros, ld = cenario
    carregar_bootstrap(banco_limpo, ld, parametros)
    alvo = parametros.data_bootstrap + timedelta(days=3)
    avancar_ate(banco_limpo, ld, parametros, alvo)
    segunda = avancar_ate(banco_limpo, ld, parametros, alvo)
    assert segunda.dias == []
    _comparar_com_banco(banco_limpo, ld, alvo)


def test_bootstrap_duas_vezes_e_recusado(banco_limpo, cenario):
    parametros, ld = cenario
    carregar_bootstrap(banco_limpo, ld, parametros)
    with pytest.raises(ErroCarga, match="já foi carregado"):
        carregar_bootstrap(banco_limpo, ld, parametros)


def test_config_alterada_depois_do_bootstrap_e_recusada(banco_limpo, cenario):
    parametros, ld = cenario
    carregar_bootstrap(banco_limpo, ld, parametros)
    alterados = dataclasses.replace(parametros, hash_config="outro")
    with pytest.raises(ErroCarga, match="mudou"):
        avancar_ate(banco_limpo, ld, alterados, parametros.data_bootstrap + timedelta(days=1))
