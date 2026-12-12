"""Extrator das séries temporais do Banco Central (SGS) para a bronze.

O payload é gravado exatamente como veio da API (JSON bruto), ao lado de um
arquivo de metadados com URL, parâmetros, status, tamanho e hash. Tipagem e
deduplicação ficam para a silver.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import requests
import yaml
from dateutil.relativedelta import relativedelta
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    wait_none,
)

from lumen.config import RAIZ_PROJETO
from lumen.ingestion.bronze import gravar_atomico, gravar_metadados, particao_bronze, sha256

log = logging.getLogger(__name__)

CAMINHO_FONTES = RAIZ_PROJETO / "config" / "fontes.yaml"
FONTE = "bcb_sgs"


class ErroTransitorio(RuntimeError):
    """Falha que vale tentar de novo (rede, 5xx, 429)."""


class ErroPayload(RuntimeError):
    """A API respondeu, mas o conteúdo não é o esperado."""


@dataclass(frozen=True)
class Serie:
    nome: str
    codigo: int
    periodicidade: str


@dataclass(frozen=True)
class ConfigSGS:
    url_base: str
    timeout_s: float
    tentativas: int
    janela_reextracao_dias: int
    limite_anos_por_consulta: int
    series: tuple[Serie, ...]


@dataclass
class ResultadoSerie:
    serie: str
    arquivos: list[Path] = field(default_factory=list)
    registros: int = 0
    pulado: bool = False


def carregar_config(caminho: Path = CAMINHO_FONTES) -> ConfigSGS:
    bruto = yaml.safe_load(caminho.read_text(encoding="utf-8"))["bcb_sgs"]
    return ConfigSGS(
        url_base=bruto["url_base"],
        timeout_s=float(bruto["timeout_s"]),
        tentativas=int(bruto["tentativas"]),
        janela_reextracao_dias=int(bruto["janela_reextracao_dias"]),
        limite_anos_por_consulta=int(bruto["limite_anos_por_consulta"]),
        series=tuple(Serie(**s) for s in bruto["series"]),
    )


def formatar_data(dia: date) -> str:
    """A API do SGS usa dd/MM/aaaa."""
    return dia.strftime("%d/%m/%Y")


def janelas(inicio: date, fim: date, anos: int) -> Iterator[tuple[date, date]]:
    """Divide [inicio, fim] em janelas que respeitam o limite de anos da API."""
    if inicio > fim:
        raise ValueError("inicio depois de fim")
    atual = inicio
    while atual <= fim:
        limite = min(fim, atual + relativedelta(years=anos) - timedelta(days=1))
        yield atual, limite
        atual = limite + timedelta(days=1)


def _requisitar(sessao: requests.Session, url: str, params: dict[str, str], timeout: float):
    try:
        resposta = sessao.get(url, params=params, timeout=timeout)
    except (requests.ConnectionError, requests.Timeout) as erro:
        raise ErroTransitorio(f"falha de rede: {erro}") from erro
    if resposta.status_code == 429 or resposta.status_code >= 500:
        raise ErroTransitorio(f"HTTP {resposta.status_code}")
    return resposta


def _validar(conteudo: bytes) -> list[dict[str, Any]]:
    try:
        dados = json.loads(conteudo)
    except json.JSONDecodeError as erro:
        raise ErroPayload(
            "a resposta não é JSON (a API pode ter devolvido uma página HTML)"
        ) from erro
    if not isinstance(dados, list):
        raise ErroPayload(f"esperava uma lista JSON, veio {type(dados).__name__}")
    if dados and not {"data", "valor"} <= set(dados[0]):
        # mudança de esquema na origem: grava mesmo assim (bronze é bruto), mas avisa
        log.warning("campos inesperados no SGS: %s", sorted(dados[0]))
    return dados


def extrair_serie(
    serie: Serie,
    config: ConfigSGS,
    data_execucao: date,
    run_id: str,
    *,
    desde: date | None = None,
    raiz: Path | None = None,
    sessao: requests.Session | None = None,
    espera_max_s: float = 10,
) -> ResultadoSerie:
    """Extrai uma série para a bronze. Idempotente por `run_id`."""
    resultado = ResultadoSerie(serie=serie.nome)
    pasta = particao_bronze(FONTE, serie.nome, data_execucao, raiz)
    inicio = desde or data_execucao - timedelta(days=config.janela_reextracao_dias)
    url = config.url_base.format(codigo=serie.codigo)
    sessao = sessao or requests.Session()

    for numero, (de, ate) in enumerate(
        janelas(inicio, data_execucao, config.limite_anos_por_consulta), start=1
    ):
        destino = pasta / f"{run_id}_{numero:02d}.json"
        if destino.exists():
            log.info("%s já existe; pulando (idempotência)", destino.name)
            resultado.pulado = True
            resultado.arquivos.append(destino)
            continue
        params = {
            "formato": "json",
            "dataInicial": formatar_data(de),
            "dataFinal": formatar_data(ate),
        }
        tentativas = Retrying(
            stop=stop_after_attempt(config.tentativas),
            wait=wait_exponential(multiplier=1, max=espera_max_s) if espera_max_s else wait_none(),
            retry=retry_if_exception_type(ErroTransitorio),
            reraise=True,
        )
        resposta = tentativas(_requisitar, sessao, url, params, config.timeout_s)
        if resposta.status_code == 404:
            # o SGS pode responder 404 quando não há valores no período
            log.info("%s: sem valores entre %s e %s", serie.nome, de, ate)
            continue
        resposta.raise_for_status()
        conteudo = resposta.content
        dados = _validar(conteudo)

        gravar_atomico(destino, conteudo)
        gravar_metadados(
            destino.with_suffix(".meta.json"),
            {
                "fonte": FONTE,
                "serie": serie.nome,
                "codigo": serie.codigo,
                "url": resposta.url,
                "parametros": params,
                "status_http": resposta.status_code,
                "bytes": len(conteudo),
                "sha256": sha256(conteudo),
                "registros": len(dados),
                "run_id": run_id,
                "data_execucao": data_execucao,
                "extraido_em": datetime.now(UTC),
            },
        )
        resultado.arquivos.append(destino)
        resultado.registros += len(dados)
    return resultado


def extrair_todas(
    data_execucao: date,
    run_id: str,
    *,
    desde: date | None = None,
    raiz: Path | None = None,
    config: ConfigSGS | None = None,
    sessao: requests.Session | None = None,
    espera_max_s: float = 10,
) -> list[ResultadoSerie]:
    config = config or carregar_config()
    return [
        extrair_serie(
            serie,
            config,
            data_execucao,
            run_id,
            desde=desde,
            raiz=raiz,
            sessao=sessao,
            espera_max_s=espera_max_s,
        )
        for serie in config.series
    ]
