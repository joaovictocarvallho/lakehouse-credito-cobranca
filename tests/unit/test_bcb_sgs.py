"""Extrator do SGS testado sem internet: as respostas da API são simuladas."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
import requests
import responses

from lumen.ingestion.bcb_sgs import (
    ConfigSGS,
    ErroPayload,
    ErroTransitorio,
    Serie,
    extrair_serie,
    janelas,
)

FIXTURE = Path(__file__).parents[1] / "fixtures" / "sgs_selic.json"
URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados"
DIA = date(2026, 12, 12)


@pytest.fixture
def config() -> ConfigSGS:
    return ConfigSGS(
        url_base="https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados",
        timeout_s=5,
        tentativas=3,
        janela_reextracao_dias=30,
        limite_anos_por_consulta=10,
        series=(Serie("selic_meta", 432, "diaria"),),
    )


def _extrair(config, tmp_path, run_id="run1", **kwargs):
    return extrair_serie(
        config.series[0], config, DIA, run_id, raiz=tmp_path, espera_max_s=0, **kwargs
    )


@responses.activate
def test_sucesso_grava_payload_bruto_e_metadados(config, tmp_path):
    corpo = FIXTURE.read_bytes()
    responses.get(URL, body=corpo, status=200, content_type="application/json")

    resultado = _extrair(config, tmp_path)

    arquivo = resultado.arquivos[0]
    assert arquivo.read_bytes() == corpo  # bronze guarda exatamente o que veio
    assert arquivo.parent.name == "ingestion_date=2026-12-12"
    meta = json.loads(arquivo.with_suffix(".meta.json").read_text())
    assert meta["registros"] == 3
    assert meta["parametros"]["dataInicial"] == "12/11/2026"
    assert meta["parametros"]["dataFinal"] == "12/12/2026"
    assert resultado.registros == 3


@responses.activate
def test_erro_500_e_repetido_ate_funcionar(config, tmp_path):
    responses.get(URL, status=500)
    responses.get(URL, body=FIXTURE.read_bytes(), status=200)

    resultado = _extrair(config, tmp_path)

    assert len(responses.calls) == 2
    assert resultado.registros == 3


@responses.activate
def test_api_fora_do_ar_falha_sem_arquivo_parcial(config, tmp_path):
    for _ in range(3):
        responses.get(URL, status=503)

    with pytest.raises(ErroTransitorio):
        _extrair(config, tmp_path)

    assert len(responses.calls) == 3
    assert not list(tmp_path.rglob("*.json"))
    assert not list(tmp_path.rglob("*.tmp"))


@responses.activate
def test_timeout_e_tratado_como_transitorio(config, tmp_path):
    for _ in range(3):
        responses.get(URL, body=requests.Timeout("lento demais"))

    with pytest.raises(ErroTransitorio):
        _extrair(config, tmp_path)
    assert len(responses.calls) == 3


@responses.activate
def test_resposta_que_nao_e_json_e_recusada(config, tmp_path):
    responses.get(URL, body="<html>manutenção</html>", status=200)

    with pytest.raises(ErroPayload):
        _extrair(config, tmp_path)
    assert not list(tmp_path.rglob("*.json"))


@responses.activate
def test_sem_valores_no_periodo_nao_grava_arquivo(config, tmp_path):
    responses.get(URL, status=404)
    resultado = _extrair(config, tmp_path)
    assert resultado.arquivos == []


@responses.activate
def test_mesmo_run_id_nao_chama_a_api_de_novo(config, tmp_path):
    responses.get(URL, body=FIXTURE.read_bytes(), status=200)
    _extrair(config, tmp_path)
    segundo = _extrair(config, tmp_path)
    assert segundo.pulado
    assert len(responses.calls) == 1


@responses.activate
def test_carga_historica_longa_e_dividida_em_janelas(config, tmp_path):
    responses.get(URL, body=FIXTURE.read_bytes(), status=200)
    responses.get(URL, body=FIXTURE.read_bytes(), status=200)

    resultado = _extrair(config, tmp_path, desde=date(2010, 1, 1))

    assert len(resultado.arquivos) == 2
    assert len(responses.calls) == 2


def test_janelas_respeitam_o_limite_de_anos():
    partes = list(janelas(date(2010, 1, 1), date(2026, 12, 12), anos=10))
    assert partes == [
        (date(2010, 1, 1), date(2019, 12, 31)),
        (date(2020, 1, 1), date(2026, 12, 12)),
    ]
