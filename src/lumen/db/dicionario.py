"""Gera o dicionário de dados em Markdown a partir dos comentários do banco.

A fonte da verdade é o próprio banco (COMMENT ON), então o dicionário nunca
fica desatualizado em relação ao esquema: basta regerar com `make dicionario`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import psycopg

SCHEMAS_DOCUMENTADOS = ("core", "etl", "sim")
MARCA_PII = "[PII]"


@dataclass
class Coluna:
    nome: str
    tipo: str
    nula: bool
    padrao: str | None
    comentario: str | None

    @property
    def pii(self) -> bool:
        return bool(self.comentario and self.comentario.startswith(MARCA_PII))

    @property
    def descricao(self) -> str:
        texto = self.comentario or ""
        return texto.removeprefix(MARCA_PII).strip()


@dataclass
class Tabela:
    schema: str
    nome: str
    comentario: str | None
    colunas: list[Coluna] = field(default_factory=list)
    restricoes: list[str] = field(default_factory=list)


def ler_catalogo(conn: psycopg.Connection) -> list[Tabela]:
    tabelas: dict[tuple[str, str], Tabela] = {}
    with conn.transaction():
        linhas = conn.execute(
            """
            SELECT n.nspname, c.relname, obj_description(c.oid, 'pg_class'),
                   a.attname, format_type(a.atttypid, a.atttypmod), NOT a.attnotnull,
                   pg_get_expr(d.adbin, d.adrelid), col_description(c.oid, a.attnum)
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
            LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum
            WHERE c.relkind = 'r' AND n.nspname = ANY(%s)
            ORDER BY n.nspname, c.relname, a.attnum
            """,
            (list(SCHEMAS_DOCUMENTADOS),),
        ).fetchall()
        for schema, tabela, coment_tab, coluna, tipo, nula, padrao, coment_col in linhas:
            chave = (schema, tabela)
            if chave not in tabelas:
                tabelas[chave] = Tabela(schema, tabela, coment_tab)
            tabelas[chave].colunas.append(Coluna(coluna, tipo, nula, padrao, coment_col))

        restricoes = conn.execute(
            """
            SELECT n.nspname, c.relname, pg_get_constraintdef(k.oid)
            FROM pg_constraint k
            JOIN pg_class c ON c.oid = k.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = ANY(%s) AND k.contype IN ('c', 'u', 'f')
            """,
            (list(SCHEMAS_DOCUMENTADOS),),
        ).fetchall()
    for schema, tabela, definicao in restricoes:
        if (schema, tabela) in tabelas:
            tabelas[(schema, tabela)].restricoes.append(definicao)
    # ordena em Python: ORDER BY em texto depende da collation do servidor
    for t in tabelas.values():
        t.restricoes.sort()
    ordem = {s: i for i, s in enumerate(SCHEMAS_DOCUMENTADOS)}
    return sorted(tabelas.values(), key=lambda t: (ordem[t.schema], t.nome))


def colunas_sem_comentario(tabelas: list[Tabela]) -> list[str]:
    return [f"{t.schema}.{t.nome}.{c.nome}" for t in tabelas for c in t.colunas if not c.comentario]


def _celula(texto: str) -> str:
    return texto.replace("|", "\\|").replace("\n", " ")


def gerar_markdown(tabelas: list[Tabela]) -> str:
    partes = [
        "# Dicionário de dados",
        "",
        "> Gerado automaticamente a partir dos comentários do banco (`make dicionario`). "
        "Não edite à mão: altere os `COMMENT ON` numa nova migração.",
        "",
        "Colunas marcadas como **dado pessoal** são fictícias, mas tratadas como reais "
        "(pseudonimizadas ou descartadas na silver).",
        "",
        "## Tabelas",
        "",
    ]
    for t in tabelas:
        partes.append(f"- [`{t.schema}.{t.nome}`](#{t.schema}{t.nome}): {t.comentario or ''}")
    for t in tabelas:
        partes += [
            "",
            f"## `{t.schema}.{t.nome}`",
            "",
            t.comentario or "_Sem descrição._",
            "",
            "| Coluna | Tipo | Nulo? | Dado pessoal | Descrição |",
            "| --- | --- | --- | --- | --- |",
        ]
        for c in t.colunas:
            partes.append(
                f"| `{c.nome}` | `{c.tipo}` | {'sim' if c.nula else 'não'} | "
                f"{'**sim**' if c.pii else ''} | {_celula(c.descricao)} |"
            )
        if t.restricoes:
            partes += ["", "Restrições:", ""]
            partes += [f"- `{_celula(r)}`" for r in t.restricoes]
    return "\n".join(partes) + "\n"
