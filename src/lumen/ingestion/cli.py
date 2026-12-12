"""Linha de comando da ingestão: `lumen-ingestao bcb | postgres`."""

from __future__ import annotations

import logging
from datetime import date

import typer

from lumen.ingestion.bcb_sgs import extrair_todas
from lumen.ingestion.bronze import novo_run_id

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


if __name__ == "__main__":
    app()
