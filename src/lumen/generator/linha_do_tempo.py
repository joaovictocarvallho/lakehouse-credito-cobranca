"""Estrutura da linha do tempo e sua materialização por data."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

# Ordem de carga: respeita as chaves estrangeiras.
TABELAS: tuple[str, ...] = (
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

CHAVES: dict[str, str] = {
    "produto": "produto_id",
    "assessoria": "assessoria_id",
    "cliente": "cliente_id",
    "contrato": "contrato_id",
    "parcela": "parcela_id",
    "acordo": "acordo_id",
    "parcela_acordo": "parcela_acordo_id",
    "pagamento": "pagamento_id",
    "acao_cobranca": "acao_id",
}

COLUNAS: dict[str, tuple[str, ...]] = {
    "produto": ("produto_id", "nome", "tipo"),
    "assessoria": ("assessoria_id", "nome", "tipo"),
    "cliente": (
        "cliente_id",
        "cpf",
        "nome",
        "data_nascimento",
        "email",
        "telefone",
        "uf",
        "cidade",
        "renda_mensal",
        "faixa_score",
        "data_cadastro",
    ),
    "contrato": (
        "contrato_id",
        "cliente_id",
        "produto_id",
        "data_contratacao",
        "valor_principal",
        "taxa_juros_am",
        "qtd_parcelas",
        "canal_originacao",
        "status",
    ),
    "parcela": (
        "parcela_id",
        "contrato_id",
        "numero",
        "data_vencimento",
        "valor_parcela",
        "status",
    ),
    "acordo": (
        "acordo_id",
        "contrato_id",
        "data_acordo",
        "valor_divida",
        "valor_acordado",
        "qtd_parcelas",
        "status",
    ),
    "parcela_acordo": (
        "parcela_acordo_id",
        "acordo_id",
        "numero",
        "data_vencimento",
        "valor",
        "status",
    ),
    "pagamento": (
        "pagamento_id",
        "parcela_id",
        "parcela_acordo_id",
        "id_transacao_gateway",
        "pago_em",
        "valor",
        "meio",
    ),
    "acao_cobranca": (
        "acao_id",
        "contrato_id",
        "assessoria_id",
        "canal",
        "executada_em",
        "resultado",
        "custo",
    ),
}


@dataclass
class Linha:
    """Uma linha de tabela: quando passa a existir e como muda depois."""

    pk: int
    registro: date
    campos: dict[str, Any]
    mudancas: list[tuple[date, dict[str, Any]]] = field(default_factory=list)

    def mudar(self, quando: date, **campos: Any) -> None:
        self.mudancas.append((quando, campos))

    def estado_em(self, dia: date) -> dict[str, Any] | None:
        """Estado da linha no fim do dia, ou None se ainda não existia."""
        if self.registro > dia:
            return None
        estado = dict(self.campos)
        # sort estável: mudanças do mesmo dia são aplicadas na ordem em que ocorreram
        for quando, campos in sorted(self.mudancas, key=lambda m: m[0]):
            if quando <= dia:
                estado.update(campos)
        return estado


@dataclass
class EventosDoDia:
    inserts: dict[str, list[Linha]] = field(default_factory=lambda: defaultdict(list))
    updates: dict[str, list[tuple[int, dict[str, Any]]]] = field(
        default_factory=lambda: defaultdict(list)
    )


class LinhaDoTempo:
    def __init__(self) -> None:
        self.tabelas: dict[str, dict[int, Linha]] = {t: {} for t in TABELAS}

    def adicionar(self, tabela: str, linha: Linha) -> Linha:
        if linha.pk in self.tabelas[tabela]:
            raise ValueError(f"{tabela}: chave {linha.pk} repetida")
        self.tabelas[tabela][linha.pk] = linha
        return linha

    def linhas_ate(self, tabela: str, dia: date) -> list[dict[str, Any]]:
        """Estado, no fim de `dia`, de todas as linhas registradas até `dia`."""
        estados = []
        for linha in self.tabelas[tabela].values():
            estado = linha.estado_em(dia)
            if estado is not None:
                estados.append(estado)
        return sorted(estados, key=lambda e: e[CHAVES[tabela]])

    def eventos_por_dia(self) -> dict[date, EventosDoDia]:
        """Índice dia -> inserts e updates daquele dia (para a operação diária)."""
        indice: dict[date, EventosDoDia] = defaultdict(EventosDoDia)
        for tabela in TABELAS:
            for linha in self.tabelas[tabela].values():
                indice[linha.registro].inserts[tabela].append(linha)
                por_dia: dict[date, dict[str, Any]] = {}
                for quando, campos in linha.mudancas:
                    if quando > linha.registro:
                        por_dia.setdefault(quando, {}).update(campos)
                for quando, campos in por_dia.items():
                    indice[quando].updates[tabela].append((linha.pk, campos))
        return indice

    def contagens(self, dia: date | None = None) -> dict[str, int]:
        if dia is None:
            return {t: len(linhas) for t, linhas in self.tabelas.items()}
        return {
            t: sum(1 for linha in linhas.values() if linha.registro <= dia)
            for t, linhas in self.tabelas.items()
        }

    def assinatura(self) -> str:
        """Hash de todo o conteúdo: mesma semente e mesma config => mesmo hash."""
        h = hashlib.sha256()
        for tabela in TABELAS:
            for pk in sorted(self.tabelas[tabela]):
                linha = self.tabelas[tabela][pk]
                registro = [tabela, pk, linha.registro, linha.campos, linha.mudancas]
                h.update(json.dumps(registro, default=str, sort_keys=True).encode())
        return h.hexdigest()
