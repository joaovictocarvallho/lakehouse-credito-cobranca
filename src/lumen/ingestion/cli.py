"""Linha de comando da ingestão: `lumen-ingestao bcb | postgres`."""

from __future__ import annotations

import logging
from datetime import date

import typer

from lumen.db.conexao import conectar
from lumen.ingestion.bcb_sgs import extrair_todas
from lumen.ingestion.bronze import novo_run_id
from lumen.ingestion.postgres_incremental import data_de_negocio
from lumen.ingestion.postgres_incremental import extrair_todas as extrair_postgres

app = typer.Typer(help="Ingestão de dados para a camada bronze.", no_args_is_help=True)


@app.callback()
def _configurar_log(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def _data(texto: str | None) -> date:
    return date.fromisoformat(texto) if texto else date.today()


@app.command()
def bcb(
    data_execucao: str | None = typer.Option(
        None, "--data-execucao", help="Data lógica da execução (AAAA-MM-DD). Padrão: hoje."
    ),
    desde: str | None = typer.Option(
        None, "--desde", help="Carga histórica a partir desta data (AAAA-MM-DD)."
    ),
    run_id: str | None = typer.Option(None, "--run-id", help="Reutilize para reprocessar."),
) -> None:
    """Extrai as séries do Banco Central configuradas em config/fontes.yaml."""
    execucao = run_id or novo_run_id()
    resultados = extrair_todas(
        _data(data_execucao), execucao, desde=date.fromisoformat(desde) if desde else None
    )
    typer.echo(f"run_id {execucao}")
    for r in resultados:
        estado = "já existia" if r.pulado else f"{r.registros} registros"
        typer.echo(f"  {r.serie:<12} {estado} em {len(r.arquivos)} arquivo(s)")


@app.command()
def postgres(
    data_execucao: str | None = typer.Option(
        None,
        "--data-execucao",
        help="Data lógica (AAAA-MM-DD). Padrão: a data de negócio simulada (sim.data_atual()).",
    ),
    tabela: list[str] | None = typer.Option(
        None, "--tabela", help="Extrai só estas tabelas (pode repetir)."
    ),
    run_id: str | None = typer.Option(None, "--run-id", help="Reutilize para reprocessar."),
) -> None:
    """Extrai o PostgreSQL para a bronze (incremental por watermark)."""
    execucao = run_id or novo_run_id()
    with conectar() as conn:
        dia = date.fromisoformat(data_execucao) if data_execucao else data_de_negocio(conn)
        resultados = extrair_postgres(conn, dia, execucao, tabelas=tabela)
    typer.echo(f"data de execução {dia}")
    typer.echo(f"run_id {execucao}")
    for r in resultados:
        typer.echo(f"  {r.tabela:<16} {r.status:<10} {r.linhas:>8,} linhas")


if __name__ == "__main__":
    app()
