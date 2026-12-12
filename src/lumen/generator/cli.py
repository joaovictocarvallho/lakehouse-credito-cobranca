"""Linha de comando do gerador: `lumen-gerador bootstrap | daily | resumo`."""

from __future__ import annotations

import logging
import time
from datetime import date, timedelta
from pathlib import Path

import typer

from lumen.db.conexao import conectar
from lumen.generator.carga import avancar_ate, carregar_bootstrap, ultima_data
from lumen.generator.parametros import CAMINHO_PADRAO, carregar_parametros
from lumen.generator.simulador import gerar_linha_do_tempo

app = typer.Typer(help="Gerador de dados sintéticos da Lumen Crédito.", no_args_is_help=True)
OpcaoConfig = typer.Option(CAMINHO_PADRAO, "--config", help="Arquivo de parâmetros.")


@app.callback()
def _configurar_log(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def _gerar(config: Path):
    inicio = time.perf_counter()
    parametros = carregar_parametros(config)
    linha_do_tempo = gerar_linha_do_tempo(parametros)
    typer.echo(f"Linha do tempo gerada em {time.perf_counter() - inicio:.1f}s.")
    return parametros, linha_do_tempo


@app.command()
def bootstrap(config: Path = OpcaoConfig) -> None:
    """Carrega o histórico até `data_bootstrap` num banco vazio."""
    parametros, linha_do_tempo = _gerar(config)
    with conectar() as conn:
        contagens = carregar_bootstrap(conn, linha_do_tempo, parametros)
    typer.echo(f"Bootstrap até {parametros.data_bootstrap}:")
    for tabela, total in contagens.items():
        typer.echo(f"  {tabela:<16} {total:>9,}")


@app.command()
def daily(
    dias: int = typer.Option(1, "--dias", min=1, help="Quantos dias avançar."),
    ate: str | None = typer.Option(None, "--ate", help="Avança até esta data (AAAA-MM-DD)."),
    config: Path = OpcaoConfig,
) -> None:
    """Avança a operação simulada, aplicando inserts e updates dia a dia."""
    parametros, linha_do_tempo = _gerar(config)
    with conectar() as conn:
        atual = ultima_data(conn)
        if atual is None:
            typer.echo("Banco sem bootstrap. Rode `lumen-gerador bootstrap` antes.")
            raise typer.Exit(code=1)
        alvo = date.fromisoformat(ate) if ate else atual + timedelta(days=dias)
        resumo = avancar_ate(conn, linha_do_tempo, parametros, alvo)
    if not resumo.dias:
        typer.echo(f"Nada a fazer: o banco já está em {atual}.")
        return
    typer.echo(f"Avançou de {resumo.dias[0]} até {resumo.dias[-1]} ({len(resumo.dias)} dia(s)).")
    for tabela in resumo.inserts.keys() | resumo.updates.keys():
        typer.echo(
            f"  {tabela:<16} inserts {resumo.inserts.get(tabela, 0):>7,}"
            f"  updates {resumo.updates.get(tabela, 0):>7,}"
        )


@app.command()
def resumo(config: Path = OpcaoConfig) -> None:
    """Mostra volumes da linha do tempo (sem tocar no banco)."""
    parametros, linha_do_tempo = _gerar(config)
    no_bootstrap = linha_do_tempo.contagens(parametros.data_bootstrap)
    total = linha_do_tempo.contagens()
    typer.echo(f"Horizonte: {parametros.data_inicio} a {parametros.data_fim}")
    typer.echo(f"{'tabela':<16} {'até bootstrap':>14} {'horizonte':>12}")
    for tabela in total:
        typer.echo(f"{tabela:<16} {no_bootstrap[tabela]:>14,} {total[tabela]:>12,}")
    typer.echo(f"Assinatura: {linha_do_tempo.assinatura()[:16]}")


if __name__ == "__main__":
    app()
