"""Linha de comando do banco: `lumen-db migrate | status | reset`."""

import logging
from pathlib import Path

import typer

from lumen.config import RAIZ_PROJETO
from lumen.db.conexao import conectar
from lumen.db.dicionario import colunas_sem_comentario, gerar_markdown, ler_catalogo
from lumen.db.migrate import aplicar_migracoes, listar_migracoes, migracoes_aplicadas, resetar

app = typer.Typer(help="Migrações do banco transacional.", no_args_is_help=True)


@app.callback()
def _configurar_log() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


@app.command()
def migrate() -> None:
    """Aplica as migrações pendentes."""
    with conectar() as conn:
        novas = aplicar_migracoes(conn)
    typer.echo(f"{len(novas)} migração(ões) aplicada(s).")


@app.command()
def status() -> None:
    """Mostra quais migrações já foram aplicadas."""
    with conectar() as conn:
        aplicadas = migracoes_aplicadas(conn)
    for m in listar_migracoes():
        marca = "aplicada" if m.versao in aplicadas else "PENDENTE"
        typer.echo(f"V{m.versao:03d}__{m.nome}: {marca}")


@app.command()
def reset(
    sim: bool = typer.Option(False, "--sim", help="Confirma que os dados serão apagados."),
) -> None:
    """Apaga os schemas do projeto e reaplica as migrações."""
    if not sim:
        typer.echo("Isto apaga todos os dados. Rode de novo com --sim para confirmar.")
        raise typer.Exit(code=1)
    with conectar() as conn:
        resetar(conn)
        novas = aplicar_migracoes(conn)
    typer.echo(f"Banco recriado com {len(novas)} migração(ões).")


CAMINHO_DICIONARIO = RAIZ_PROJETO / "docs" / "dicionario" / "banco.md"


@app.command()
def dicionario(
    saida: Path = typer.Option(CAMINHO_DICIONARIO, "--saida", help="Arquivo Markdown gerado."),
) -> None:
    """Gera o dicionário de dados a partir dos comentários do banco."""
    with conectar() as conn:
        tabelas = ler_catalogo(conn)
    faltando = colunas_sem_comentario(tabelas)
    if faltando:
        typer.echo("Colunas sem comentário: " + ", ".join(faltando))
        raise typer.Exit(code=1)
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(gerar_markdown(tabelas), encoding="utf-8")
    typer.echo(f"{len(tabelas)} tabelas documentadas em {saida}")


if __name__ == "__main__":
    app()
