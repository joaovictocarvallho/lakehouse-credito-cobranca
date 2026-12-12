"""Leitura e validação de `config/simulacao.yaml`."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from lumen.config import RAIZ_PROJETO

CAMINHO_PADRAO = RAIZ_PROJETO / "config" / "simulacao.yaml"
FAIXAS = ("A", "B", "C", "D", "E")


@dataclass(frozen=True)
class Produto:
    id: int
    nome: str
    tipo: str
    peso: float
    valor: tuple[float, float]
    taxa_am: tuple[float, float]
    parcelas: tuple[int, ...]
    fator_risco: float


@dataclass(frozen=True)
class FaixaScore:
    peso: float
    renda_media: float
    p_atraso: float
    p_default: float


@dataclass(frozen=True)
class PassoRegua:
    dpd: int
    canal: str
    assessoria: int | str  # id da assessoria ou "terceirizada"
    custo: float
    p_contato: float
    p_pagamento_7d: float


@dataclass(frozen=True)
class Parametros:
    semente: int
    data_inicio: date
    data_bootstrap: date
    data_fim: date
    clientes: int
    contratos_por_cliente: dict[int, float]
    dias_entre_contratos: tuple[int, int]
    produtos: tuple[Produto, ...]
    canais_originacao: dict[str, dict[str, float]]
    faixas: dict[str, FaixaScore]
    mudanca_score_mensal: float
    assessorias: tuple[dict[str, Any], ...]
    regua: tuple[PassoRegua, ...]  # já expandida (passos repetidos viram vários)
    acordos: dict[str, Any]
    pagamentos: dict[str, Any]
    sujeira: dict[str, float]
    hash_config: str

    @property
    def ids_terceirizadas(self) -> list[int]:
        return [a["id"] for a in self.assessorias if a["tipo"] == "terceirizada"]


def _expandir_regua(passos: list[dict[str, Any]]) -> tuple[PassoRegua, ...]:
    expandida = []
    for passo in passos:
        repetir = passo.get("repetir_a_cada_dias")
        ate = passo.get("ate_dpd", passo["dpd"])
        dpds = range(passo["dpd"], ate + 1, repetir) if repetir else [passo["dpd"]]
        for dpd in dpds:
            expandida.append(
                PassoRegua(
                    dpd=dpd,
                    canal=passo["canal"],
                    assessoria=passo["assessoria"],
                    custo=float(passo["custo"]),
                    p_contato=float(passo["p_contato"]),
                    p_pagamento_7d=float(passo["p_pagamento_7d"]),
                )
            )
    return tuple(sorted(expandida, key=lambda p: p.dpd))


def carregar_parametros(caminho: Path = CAMINHO_PADRAO) -> Parametros:
    bruto = caminho.read_bytes()
    cfg = yaml.safe_load(bruto)
    cal = cfg["calendario"]
    data_inicio = cal["data_inicio_historico"]
    data_bootstrap = cal["data_bootstrap"]
    if not data_inicio < data_bootstrap:
        raise ValueError("data_inicio_historico precisa ser anterior a data_bootstrap")

    faixas = {nome: FaixaScore(**cfg["faixas_score"][nome]) for nome in FAIXAS}
    produtos = tuple(
        Produto(
            id=p["id"],
            nome=p["nome"],
            tipo=p["tipo"],
            peso=p["peso"],
            valor=tuple(p["valor"]),
            taxa_am=tuple(p["taxa_am"]),
            parcelas=tuple(p["parcelas"]),
            fator_risco=p["fator_risco"],
        )
        for p in cfg["produtos"]
    )
    return Parametros(
        semente=int(cfg["semente"]),
        data_inicio=data_inicio,
        data_bootstrap=data_bootstrap,
        data_fim=data_bootstrap + timedelta(days=int(cal["dias_futuros"])),
        clientes=int(cfg["volume"]["clientes"]),
        contratos_por_cliente={
            int(k): v for k, v in cfg["volume"]["contratos_por_cliente"].items()
        },
        dias_entre_contratos=tuple(cfg["volume"]["dias_entre_contratos"]),
        produtos=produtos,
        canais_originacao=cfg["canais_originacao"],
        faixas=faixas,
        mudanca_score_mensal=float(cfg["mudanca_score_mensal"]),
        assessorias=tuple(cfg["assessorias"]),
        regua=_expandir_regua(cfg["regua_cobranca"]),
        acordos=cfg["acordos"],
        pagamentos=cfg["pagamentos"],
        sujeira={k: float(v) for k, v in cfg["sujeira"].items()},
        hash_config=hashlib.sha256(bruto).hexdigest(),
    )
