"""Pipeline de ponta a ponta pelos comandos reais, como um usuário rodaria.

migrate -> bootstrap -> daily (3 dias) -> ingestão -> ingestão de novo.
Usa um banco temporário, um lake temporário e uma configuração pequena.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pyarrow.parquet as pq
import pytest
import yaml

from lumen.generator.parametros import CAMINHO_PADRAO

pytestmark = [pytest.mark.integration, pytest.mark.e2e]

TABELAS = (
    "produto",
    "assessoria",
    "cliente",
    "contrato",
    "parcela",
    "acordo",
    "parcela_acordo",
    "pagamento",
    "acao_cobranca",
)


@pytest.fixture
def ambiente(banco_exclusivo: str, tmp_path: Path) -> dict[str, str]:
    config = yaml.safe_load(CAMINHO_PADRAO.read_text(encoding="utf-8"))
    config["volume"]["clientes"] = 200
    caminho_config = tmp_path / "simulacao.yaml"
    caminho_config.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")

    partes = dict(item.split("=", 1) for item in banco_exclusivo.split())
    env = os.environ | {
        "PGHOST": partes["host"],
        "PGPORT": partes["port"],
        "PGUSER": partes["user"],
        "PGDATABASE": partes["dbname"],
        "LUMEN_LAKE_PATH": str(tmp_path / "lake"),
        "LUMEN_INGESTAO_LOOKBACK_MIN": "0",
        "LUMEN_CONFIG_E2E": str(caminho_config),
    }
    if "password" in partes:
        env["PGPASSWORD"] = partes["password"]
    return env


def _rodar(env: dict[str, str], modulo: str, *args: str) -> str:
    resultado = subprocess.run(
        [sys.executable, "-m", modulo, *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    return resultado.stdout


def test_pipeline_completo(ambiente: dict[str, str], banco_exclusivo: str):
    config = ambiente["LUMEN_CONFIG_E2E"]
    _rodar(ambiente, "lumen.db.cli", "migrate")
    _rodar(ambiente, "lumen.generator.cli", "bootstrap", "--config", config)
    _rodar(ambiente, "lumen.generator.cli", "daily", "--dias", "3", "--config", config)
    # sem --data-execucao: a data lógica é a data simulada (bootstrap + 3 dias)
    saida = _rodar(ambiente, "lumen.ingestion.cli", "postgres", "--run-id", "e2e1")
    assert "e2e1" in saida
    assert "2026-12-03" in saida

    lake = Path(ambiente["LUMEN_LAKE_PATH"])
    with psycopg.connect(banco_exclusivo) as conn:
        assert str(conn.execute("SELECT sim.data_atual()").fetchone()[0]) == "2026-12-03"
        for tabela in TABELAS:
            no_banco = conn.execute(f"SELECT count(*) FROM core.{tabela}").fetchone()[0]
            arquivos = list((lake / "bronze" / "postgres" / tabela).rglob("e2e1.parquet"))
            assert {a.parent.name for a in arquivos} == {"ingestion_date=2026-12-03"}
            na_bronze = sum(pq.read_metadata(a).num_rows for a in arquivos)
            assert na_bronze == no_banco, tabela
        status = conn.execute(
            "SELECT status, count(*) FROM etl.execucoes WHERE run_id = 'e2e1' GROUP BY 1"
        ).fetchall()
        assert status == [("sucesso", 9)]

    # segunda ingestão sem mudanças: só as tabelas de carga completa gravam arquivo
    _rodar(
        ambiente,
        "lumen.ingestion.cli",
        "postgres",
        "--data-execucao",
        "2026-12-03",
        "--run-id",
        "e2e2",
    )
    with psycopg.connect(banco_exclusivo) as conn:
        sem_dados = conn.execute(
            "SELECT count(*) FROM etl.execucoes WHERE run_id = 'e2e2' AND status = 'sem_dados'"
        ).fetchone()[0]
    assert sem_dados == 7
