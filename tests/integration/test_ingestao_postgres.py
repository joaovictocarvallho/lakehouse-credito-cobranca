"""Ingestão incremental do PostgreSQL para a bronze (Etapa 5)."""

from __future__ import annotations

import dataclasses
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pyarrow.parquet as pq
import pytest

from lumen.db.migrate import aplicar_migracoes, resetar
from lumen.generator.carga import avancar_ate, carregar_bootstrap
from lumen.generator.parametros import carregar_parametros
from lumen.generator.simulador import gerar_linha_do_tempo
from lumen.ingestion.postgres_incremental import data_de_negocio, extrair_todas, ler_watermark

pytestmark = pytest.mark.integration

SEM_JANELA = timedelta(0)
DIA = date(2026, 12, 1)


@pytest.fixture(scope="module")
def cenario():
    parametros = dataclasses.replace(carregar_parametros(), clientes=150)
    return parametros, gerar_linha_do_tempo(parametros)


@pytest.fixture
def banco(banco_migrado: str, cenario):
    parametros, ld = cenario
    with psycopg.connect(banco_migrado) as conn:
        resetar(conn)
        aplicar_migracoes(conn)
        carregar_bootstrap(conn, ld, parametros)
        yield conn


def _contar(conn, tabela: str) -> int:
    return conn.execute(f"SELECT count(*) FROM core.{tabela}").fetchone()[0]


def _ler(arquivo: Path):
    return pq.read_table(arquivo)


def test_primeira_execucao_extrai_tudo_com_tipos_e_linhagem(banco, tmp_path):
    resultados = extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA)

    for r in resultados:
        assert r.linhas == _contar(banco, r.tabela), r.tabela
        tabela = _ler(r.arquivo)
        assert {"_run_id", "_ingested_at", "_source", "_data_execucao"} <= set(tabela.column_names)
        assert r.arquivo.parent.name == "ingestion_date=2026-12-01"

    parcela = next(r for r in resultados if r.tabela == "parcela")
    assert str(_ler(parcela.arquivo).schema.field("valor_parcela").type) == "decimal128(14, 2)"


def test_segunda_execucao_sem_mudancas_nao_grava_nada(banco, tmp_path):
    extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA)
    segunda = extrair_todas(banco, DIA, "run2", raiz=tmp_path, lookback=SEM_JANELA)

    incrementais = [r for r in segunda if r.tabela not in {"produto", "assessoria"}]
    assert all(r.status == "sem_dados" and r.arquivo is None for r in incrementais)
    tabelas_com_arquivo = sorted(a.parent.parent.name for a in tmp_path.rglob("run2.parquet"))
    assert tabelas_com_arquivo == ["assessoria", "produto"]  # só as de carga completa


def test_incremental_pega_exatamente_o_que_mudou(banco, tmp_path, cenario):
    parametros, ld = cenario
    primeira = extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA)
    wm = {r.tabela: r.wm_fim for r in primeira}

    avancar_ate(banco, ld, parametros, parametros.data_bootstrap + timedelta(days=5))
    banco.commit()
    segunda = extrair_todas(
        banco, DIA + timedelta(days=5), "run2", raiz=tmp_path, lookback=SEM_JANELA
    )

    for r in segunda:
        if r.tabela in {"produto", "assessoria"}:
            continue
        chave = f"{r.tabela}_id" if r.tabela != "acao_cobranca" else "acao_id"
        esperado = {
            linha[0]
            for linha in banco.execute(
                f"SELECT {chave} FROM core.{r.tabela} WHERE updated_at > %s", (wm[r.tabela],)
            ).fetchall()
        }
        extraido = set(_ler(r.arquivo).column(chave).to_pylist()) if r.arquivo else set()
        assert extraido == esperado, r.tabela


def test_janela_de_seguranca_rele_linhas_recentes(banco, tmp_path):
    extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA)
    com_janela = extrair_todas(
        banco, DIA, "run2", raiz=tmp_path, lookback=timedelta(minutes=10), tabelas=["parcela"]
    )
    # tudo foi inserido há segundos: a janela relê as mesmas linhas (a silver deduplica)
    assert com_janela[0].linhas == _contar(banco, "parcela")


def test_mesmo_run_id_e_idempotente_e_recupera_o_watermark(banco, tmp_path):
    extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA, tabelas=["contrato"])
    wm_original = ler_watermark(banco, "contrato")

    # simula uma queda entre gravar o arquivo e avançar o watermark
    banco.execute("DELETE FROM etl.watermarks WHERE tabela = 'contrato'")
    banco.commit()

    repeticao = extrair_todas(
        banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA, tabelas=["contrato"]
    )
    assert repeticao[0].status == "pulado"
    assert ler_watermark(banco, "contrato") == wm_original
    assert len(list(tmp_path.rglob("*.parquet"))) == 1


def test_execucoes_ficam_registradas(banco, tmp_path):
    extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA)
    linhas = banco.execute(
        "SELECT entidade, status FROM etl.execucoes WHERE run_id = 'run1'"
    ).fetchall()
    assert len(linhas) == 9
    assert {s for _, s in linhas} == {"sucesso"}


def test_data_padrao_e_a_data_de_negocio_simulada(banco, cenario):
    parametros, _ = cenario
    assert data_de_negocio(banco) == parametros.data_bootstrap


def test_carga_completa_nao_cria_watermark_nem_ao_repetir(banco, tmp_path):
    extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA, tabelas=["produto"])
    extrair_todas(banco, DIA, "run1", raiz=tmp_path, lookback=SEM_JANELA, tabelas=["produto"])
    assert ler_watermark(banco, "produto") is None
