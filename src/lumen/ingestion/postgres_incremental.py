"""Extração incremental do PostgreSQL para Parquet na bronze.

Como funciona, para cada tabela:

1. Lê o watermark salvo (`etl.watermarks`) e o relógio do banco (`now()`),
   que vira o limite superior desta execução.
2. Seleciona `updated_at > watermark - janela_de_seguranca` e
   `updated_at <= limite_superior`. A janela de segurança relê alguns minutos
   para não perder linhas de transações que estavam abertas na execução
   anterior. Isso pode trazer linhas repetidas, de propósito: a silver
   deduplica ("pelo menos uma vez" + deduplicação).
3. Grava um Parquet tipado a partir do esquema do banco (dinheiro como
   decimal, horários em UTC), com colunas de linhagem.
4. Só então avança o watermark e registra a execução em `etl.execucoes`.

Exclusões físicas não são capturadas por watermark: por isso o OLTP usa
exclusão lógica (`deleted_at`). CDC com Debezium é uma extensão futura.
"""

from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pyarrow as pa
import pyarrow.parquet as pq
import yaml
from psycopg import sql

from lumen.config import RAIZ_PROJETO, obter_configuracao
from lumen.ingestion.bronze import particao_bronze

log = logging.getLogger(__name__)

CAMINHO_CONFIG = RAIZ_PROJETO / "config" / "ingestao.yaml"
FONTE = "postgres"
CHAVE_WM_FIM = b"lumen.wm_fim"
COLUNAS_LINHAGEM = ("_run_id", "_ingested_at", "_source", "_data_execucao")


@dataclass(frozen=True)
class ConfigTabela:
    nome: str
    modo: str  # "completo" | "incremental"
    coluna: str | None = None


@dataclass(frozen=True)
class ConfigIngestao:
    schema: str
    tamanho_lote: int
    tabelas: tuple[ConfigTabela, ...]


@dataclass
class ResultadoTabela:
    tabela: str
    status: str
    linhas: int
    arquivo: Path | None
    wm_inicio: datetime | None
    wm_fim: datetime


def carregar_config(caminho: Path = CAMINHO_CONFIG) -> ConfigIngestao:
    bruto = yaml.safe_load(caminho.read_text(encoding="utf-8"))["postgres"]
    return ConfigIngestao(
        schema=bruto["schema"],
        tamanho_lote=int(bruto["tamanho_lote"]),
        tabelas=tuple(ConfigTabela(**t) for t in bruto["tabelas"]),
    )


# --------------------------------------------------------------------- esquema
def tipo_arrow(data_type: str, precisao: int | None, escala: int | None) -> pa.DataType:
    """Converte o tipo do PostgreSQL (information_schema) para o tipo Arrow/Parquet."""
    mapa: dict[str, pa.DataType] = {
        "bigint": pa.int64(),
        "integer": pa.int32(),
        "smallint": pa.int16(),
        "text": pa.string(),
        "character varying": pa.string(),
        "character": pa.string(),
        "date": pa.date32(),
        "timestamp with time zone": pa.timestamp("us", tz="UTC"),
        "timestamp without time zone": pa.timestamp("us"),
        "boolean": pa.bool_(),
        "double precision": pa.float64(),
        "real": pa.float32(),
    }
    if data_type == "numeric":
        # dinheiro nunca vira float: mantém precisão e escala exatas
        return pa.decimal128(precisao or 38, escala if escala is not None else 10)
    if data_type not in mapa:
        raise ValueError(f"tipo sem mapeamento para Parquet: {data_type}")
    return mapa[data_type]


def esquema_da_tabela(conn: psycopg.Connection, schema: str, tabela: str) -> pa.Schema:
    linhas = conn.execute(
        """
        SELECT column_name, data_type, numeric_precision, numeric_scale
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
        ORDER BY ordinal_position
        """,
        (schema, tabela),
    ).fetchall()
    if not linhas:
        raise ValueError(f"tabela {schema}.{tabela} não encontrada")
    campos = [pa.field(nome, tipo_arrow(tipo, prec, esc)) for nome, tipo, prec, esc in linhas]
    campos += [
        pa.field("_run_id", pa.string(), nullable=False),
        pa.field("_ingested_at", pa.timestamp("us", tz="UTC"), nullable=False),
        pa.field("_source", pa.string(), nullable=False),
        pa.field("_data_execucao", pa.date32(), nullable=False),
    ]
    return pa.schema(campos)


# --------------------------------------------------------------------- watermark
def ler_watermark(conn: psycopg.Connection, tabela: str) -> datetime | None:
    linha = conn.execute(
        "SELECT valor FROM etl.watermarks WHERE fonte = %s AND tabela = %s", (FONTE, tabela)
    ).fetchone()
    return linha[0] if linha else None


def gravar_watermark(conn: psycopg.Connection, tabela: str, valor: datetime) -> None:
    conn.execute(
        """
        INSERT INTO etl.watermarks (fonte, tabela, valor) VALUES (%s, %s, %s)
        ON CONFLICT (fonte, tabela)
        DO UPDATE SET valor = GREATEST(etl.watermarks.valor, EXCLUDED.valor), atualizado_em = now()
        """,
        (FONTE, tabela, valor),
    )


def _registrar_execucao(conn: psycopg.Connection, **campos: Any) -> None:
    colunas = list(campos)
    conn.execute(
        sql.SQL("INSERT INTO etl.execucoes ({}) VALUES ({})").format(
            sql.SQL(", ").join(map(sql.Identifier, colunas)),
            sql.SQL(", ").join(sql.Placeholder() * len(colunas)),
        ),
        list(campos.values()),
    )


def data_de_negocio(conn: psycopg.Connection) -> date:
    """Data de negócio corrente do OLTP (a data simulada), usada como data lógica padrão."""
    with conn.transaction():
        return conn.execute("SELECT sim.data_atual()").fetchone()[0]


# --------------------------------------------------------------------- extração
def _consulta(cfg: ConfigIngestao, tabela: ConfigTabela, esquema: pa.Schema) -> sql.Composed:
    colunas = [n for n in esquema.names if n not in COLUNAS_LINHAGEM]
    base = sql.SQL("SELECT {} FROM {}.{}").format(
        sql.SQL(", ").join(map(sql.Identifier, colunas)),
        sql.Identifier(cfg.schema),
        sql.Identifier(tabela.nome),
    )
    if tabela.modo == "completo":
        return base
    coluna = sql.Identifier(tabela.coluna or "updated_at")
    return base + sql.SQL(
        " WHERE ({col} > %(wm_inicio)s::timestamptz OR %(wm_inicio)s::timestamptz IS NULL)"
        " AND {col} <= %(wm_fim)s::timestamptz"
        " ORDER BY {col}"
    ).format(col=coluna)


def _gravar_parquet(
    conn: psycopg.Connection,
    consulta: sql.Composed,
    parametros: dict[str, Any] | None,
    esquema: pa.Schema,
    linhagem: dict[str, Any],
    destino: Path,
    tamanho_lote: int,
) -> int:
    """Lê a consulta em lotes (cursor de servidor) e grava um Parquet de forma atômica."""
    colunas_fonte = [n for n in esquema.names if n not in COLUNAS_LINHAGEM]
    temporario = destino.with_name(f".{destino.name}.{uuid.uuid4().hex[:6]}.tmp")
    total = 0
    escritor: pq.ParquetWriter | None = None
    try:
        with conn.cursor(name=f"extrai_{uuid.uuid4().hex[:8]}") as cursor:
            cursor.execute(consulta, parametros)
            while lote := cursor.fetchmany(tamanho_lote):
                colunas = list(zip(*lote, strict=True))
                arrays = [
                    pa.array(valores, type=esquema.field(nome).type)
                    for nome, valores in zip(colunas_fonte, colunas, strict=True)
                ]
                arrays += [
                    pa.array([linhagem[nome]] * len(lote), type=esquema.field(nome).type)
                    for nome in COLUNAS_LINHAGEM
                ]
                if escritor is None:
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    escritor = pq.ParquetWriter(temporario, esquema, compression="zstd")
                escritor.write_table(pa.Table.from_arrays(arrays, schema=esquema))
                total += len(lote)
        if escritor is not None:
            escritor.close()
            escritor = None
            os.replace(temporario, destino)
    finally:
        if escritor is not None:
            escritor.close()
        temporario.unlink(missing_ok=True)
    return total


def extrair_tabela(
    conn: psycopg.Connection,
    cfg: ConfigIngestao,
    tabela: ConfigTabela,
    data_execucao: date,
    run_id: str,
    *,
    raiz: Path | None = None,
    lookback: timedelta | None = None,
) -> ResultadoTabela:
    """Extrai uma tabela para a bronze. Idempotente por `run_id`.

    Exige uma conexão sem transação pendente: a leitura usa um cursor de
    servidor dentro de uma transação própria, encerrada ao fim da extração.
    """
    if conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
        raise RuntimeError("Confirme (commit) ou desfaça a transação aberta antes da ingestão.")
    if lookback is None:
        lookback = timedelta(minutes=obter_configuracao().lumen_ingestao_lookback_min)
    inicio = datetime.now(UTC)
    destino = particao_bronze(FONTE, tabela.nome, data_execucao, raiz) / f"{run_id}.parquet"

    if destino.exists():
        # o arquivo já foi gravado por esta execução; garante que o watermark
        # também avançou (cobre uma queda entre gravar o arquivo e o watermark)
        wm_fim = datetime.fromisoformat(pq.read_schema(destino).metadata[CHAVE_WM_FIM].decode())
        with conn.transaction():
            if tabela.modo == "incremental":
                gravar_watermark(conn, tabela.nome, wm_fim)
            _registrar_execucao(
                conn,
                run_id=run_id,
                passo="ingestao_bronze",
                entidade=tabela.nome,
                data_execucao=data_execucao,
                inicio=inicio,
                fim=datetime.now(UTC),
                status="pulado",
                arquivo=str(destino),
                mensagem="arquivo já existia",
            )
        return ResultadoTabela(tabela.nome, "pulado", 0, destino, None, wm_fim)

    esquema = esquema_da_tabela(conn, cfg.schema, tabela.nome)
    wm_fim = conn.execute("SELECT now()").fetchone()[0]
    wm_salvo = ler_watermark(conn, tabela.nome) if tabela.modo == "incremental" else None
    wm_inicio = wm_salvo - lookback if wm_salvo else None
    esquema = esquema.with_metadata({CHAVE_WM_FIM: wm_fim.isoformat().encode()})

    linhagem = {
        "_run_id": run_id,
        "_ingested_at": inicio,
        "_source": f"{FONTE}.{cfg.schema}.{tabela.nome}",
        "_data_execucao": data_execucao,
    }
    parametros = (
        {"wm_inicio": wm_inicio, "wm_fim": wm_fim} if tabela.modo == "incremental" else None
    )
    try:
        total = _gravar_parquet(
            conn,
            _consulta(cfg, tabela, esquema),
            parametros,
            esquema,
            linhagem,
            destino,
            cfg.tamanho_lote,
        )
    finally:
        conn.rollback()  # encerra a transação de leitura do cursor de servidor

    status = "sucesso" if total else "sem_dados"
    with conn.transaction():
        if tabela.modo == "incremental":
            gravar_watermark(conn, tabela.nome, wm_fim)
        _registrar_execucao(
            conn,
            run_id=run_id,
            passo="ingestao_bronze",
            entidade=tabela.nome,
            data_execucao=data_execucao,
            inicio=inicio,
            fim=datetime.now(UTC),
            status=status,
            linhas_lidas=total,
            linhas_gravadas=total,
            wm_inicio=wm_inicio,
            wm_fim=wm_fim,
            arquivo=str(destino) if total else None,
        )
    log.info("%s: %s, %d linhas", tabela.nome, status, total)
    return ResultadoTabela(
        tabela.nome, status, total, destino if total else None, wm_inicio, wm_fim
    )


def extrair_todas(
    conn: psycopg.Connection,
    data_execucao: date,
    run_id: str,
    *,
    tabelas: list[str] | None = None,
    raiz: Path | None = None,
    lookback: timedelta | None = None,
    config: ConfigIngestao | None = None,
) -> list[ResultadoTabela]:
    cfg = config or carregar_config()
    resultados = []
    for tabela in cfg.tabelas:
        if tabelas and tabela.nome not in tabelas:
            continue
        try:
            resultados.append(
                extrair_tabela(
                    conn, cfg, tabela, data_execucao, run_id, raiz=raiz, lookback=lookback
                )
            )
        except Exception as erro:
            conn.rollback()
            with conn.transaction():
                _registrar_execucao(
                    conn,
                    run_id=run_id,
                    passo="ingestao_bronze",
                    entidade=tabela.nome,
                    data_execucao=data_execucao,
                    inicio=datetime.now(UTC),
                    fim=datetime.now(UTC),
                    status="falha",
                    mensagem=str(erro)[:2000],
                )
            raise
    return resultados
