"""Carga da linha do tempo no PostgreSQL.

- `carregar_bootstrap`: copia (COPY) tudo o que existia até `data_bootstrap`.
- `avancar_ate`: aplica, dia a dia, os inserts e updates de cada data,
  um dia por transação. Rodar de novo para uma data já aplicada não faz nada.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import psycopg
from psycopg import sql

from lumen.generator.linha_do_tempo import CHAVES, COLUNAS, TABELAS, EventosDoDia, LinhaDoTempo
from lumen.generator.parametros import Parametros

log = logging.getLogger(__name__)


class ErroCarga(RuntimeError):
    pass


@dataclass
class ResumoCarga:
    dias: list[date] = field(default_factory=list)
    inserts: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    updates: dict[str, int] = field(default_factory=lambda: defaultdict(int))


def _ler_controle(conn: psycopg.Connection) -> dict[str, str]:
    # transação própria: não deixa uma transação implícita aberta para quem chamou
    with conn.transaction():
        return dict(conn.execute("SELECT chave, valor FROM sim.controle").fetchall())


def _gravar_controle(conn: psycopg.Connection, **valores: str) -> None:
    for chave, valor in valores.items():
        conn.execute(
            """
            INSERT INTO sim.controle (chave, valor) VALUES (%s, %s)
            ON CONFLICT (chave) DO UPDATE SET valor = EXCLUDED.valor, atualizado_em = now()
            """,
            (chave, valor),
        )


def _ajustar_sequencias(conn: psycopg.Connection) -> None:
    """Alinha as sequências de IDENTITY ao maior id inserido pelo simulador."""
    for tabela in TABELAS:
        chave = CHAVES[tabela]
        conn.execute(
            sql.SQL(
                "SELECT setval(pg_get_serial_sequence({nome}, {chave}), "
                "COALESCE((SELECT max({col}) FROM core.{tab}), 0) + 1, false)"
            ).format(
                nome=sql.Literal(f"core.{tabela}"),
                chave=sql.Literal(chave),
                col=sql.Identifier(chave),
                tab=sql.Identifier(tabela),
            )
        )


def carregar_bootstrap(
    conn: psycopg.Connection, linha_do_tempo: LinhaDoTempo, parametros: Parametros
) -> dict[str, int]:
    """Carrega o histórico até `data_bootstrap` num banco ainda vazio."""
    dia = parametros.data_bootstrap
    contagens: dict[str, int] = {}
    with conn.transaction():
        controle = _ler_controle(conn)
        if "ultima_data" in controle:
            raise ErroCarga(
                f"O banco já foi carregado até {controle['ultima_data']}. "
                "Use `daily` para avançar ou `make db-reset` para recomeçar."
            )
        for tabela in TABELAS:
            colunas = COLUNAS[tabela]
            linhas = linha_do_tempo.linhas_ate(tabela, dia)
            comando = sql.SQL("COPY core.{} ({}) FROM STDIN").format(
                sql.Identifier(tabela), sql.SQL(", ").join(map(sql.Identifier, colunas))
            )
            with conn.cursor().copy(comando) as copia:
                for estado in linhas:
                    copia.write_row([estado[c] for c in colunas])
            contagens[tabela] = len(linhas)
            log.info("bootstrap %s: %d linhas", tabela, len(linhas))
        _ajustar_sequencias(conn)
        _gravar_controle(
            conn,
            ultima_data=dia.isoformat(),
            data_bootstrap=dia.isoformat(),
            semente=str(parametros.semente),
            hash_config=parametros.hash_config,
        )
    return contagens


def _aplicar_dia(
    conn: psycopg.Connection, dia: date, eventos: EventosDoDia, resumo: ResumoCarga
) -> None:
    for tabela in TABELAS:
        novas = eventos.inserts.get(tabela, [])
        if novas:
            colunas = COLUNAS[tabela]
            comando = sql.SQL("INSERT INTO core.{} ({}) VALUES ({})").format(
                sql.Identifier(tabela),
                sql.SQL(", ").join(map(sql.Identifier, colunas)),
                sql.SQL(", ").join(sql.Placeholder() * len(colunas)),
            )
            valores = []
            for linha in novas:
                estado = linha.estado_em(dia)
                valores.append([estado[c] for c in colunas])
            conn.cursor().executemany(comando, valores)
            resumo.inserts[tabela] += len(valores)

    for tabela in TABELAS:
        # agrupa updates que mexem nas mesmas colunas num único comando
        grupos: dict[tuple[str, ...], list[list]] = defaultdict(list)
        for pk, campos in eventos.updates.get(tabela, []):
            nomes = tuple(sorted(campos))
            grupos[nomes].append([campos[n] for n in nomes] + [pk])
        for nomes, valores in grupos.items():
            comando = sql.SQL("UPDATE core.{} SET {} WHERE {} = %s").format(
                sql.Identifier(tabela),
                sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(n)) for n in nomes),
                sql.Identifier(CHAVES[tabela]),
            )
            conn.cursor().executemany(comando, valores)
            resumo.updates[tabela] += len(valores)


def avancar_ate(
    conn: psycopg.Connection,
    linha_do_tempo: LinhaDoTempo,
    parametros: Parametros,
    ate: date,
) -> ResumoCarga:
    """Avança a operação simulada até `ate` (inclusive), um dia por transação."""
    controle = _ler_controle(conn)
    if "ultima_data" not in controle:
        raise ErroCarga("Banco sem bootstrap. Rode `lumen-gerador bootstrap` primeiro.")
    if controle.get("hash_config") != parametros.hash_config:
        raise ErroCarga(
            "config/simulacao.yaml mudou depois do bootstrap. "
            "Recrie o banco (`make db-reset` e `make seed`) para usar a nova configuração."
        )
    if ate > parametros.data_fim:
        raise ErroCarga(
            f"A simulação vai só até {parametros.data_fim}. Aumente `dias_futuros` na config."
        )

    resumo = ResumoCarga()
    ultima = date.fromisoformat(controle["ultima_data"])
    indice = linha_do_tempo.eventos_por_dia()
    dia = ultima + timedelta(days=1)
    while dia <= ate:
        with conn.transaction():
            _aplicar_dia(conn, dia, indice.get(dia, EventosDoDia()), resumo)
            _gravar_controle(conn, ultima_data=dia.isoformat())
        resumo.dias.append(dia)
        log.info("dia %s aplicado", dia)
        dia += timedelta(days=1)
    if resumo.dias:
        with conn.transaction():
            _ajustar_sequencias(conn)
    return resumo


def ultima_data(conn: psycopg.Connection) -> date | None:
    valor = _ler_controle(conn).get("ultima_data")
    return date.fromisoformat(valor) if valor else None
