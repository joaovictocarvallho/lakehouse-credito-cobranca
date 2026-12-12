"""Prova que as regras de integridade do OLTP funcionam (Etapa 2)."""

import uuid
from datetime import date, timedelta

import psycopg
import pytest
from psycopg import errors

from lumen.db.migrate import aplicar_migracoes

pytestmark = pytest.mark.integration


def _cliente(conn: psycopg.Connection, cpf: str | None = None) -> int:
    cpf = cpf or str(uuid.uuid4().int)[:11]
    return conn.execute(
        """
        INSERT INTO core.cliente (cpf, nome, data_nascimento, uf, cidade, renda_mensal,
                                  faixa_score, data_cadastro)
        VALUES (%s, 'Cliente Fictício', '1990-05-10', 'SP', 'São Paulo', 3500, 'C', '2025-01-10')
        RETURNING cliente_id
        """,
        (cpf,),
    ).fetchone()[0]


def _produto(conn: psycopg.Connection) -> int:
    return conn.execute(
        "INSERT INTO core.produto (nome, tipo) VALUES (%s, 'emprestimo_pessoal') "
        "RETURNING produto_id",
        (f"Produto teste {uuid.uuid4().hex[:6]}",),
    ).fetchone()[0]


def _contrato(conn: psycopg.Connection, valor: float = 1000) -> int:
    cliente_id, produto_id = _cliente(conn), _produto(conn)
    return conn.execute(
        """
        INSERT INTO core.contrato (cliente_id, produto_id, data_contratacao, valor_principal,
                                   taxa_juros_am, qtd_parcelas, canal_originacao)
        VALUES (%s, %s, '2025-02-01', %s, 0.03, 3, 'app')
        RETURNING contrato_id
        """,
        (cliente_id, produto_id, valor),
    ).fetchone()[0]


def test_migracoes_sao_idempotentes(banco_migrado: str):
    with psycopg.connect(banco_migrado) as conn:
        assert aplicar_migracoes(conn) == []


def test_insercao_valida_funciona(conn: psycopg.Connection):
    contrato_id = _contrato(conn)
    conn.execute(
        "INSERT INTO core.parcela (contrato_id, numero, data_vencimento, valor_parcela) "
        "VALUES (%s, 1, '2025-03-01', 360.00)",
        (contrato_id,),
    )
    status = conn.execute(
        "SELECT status FROM core.parcela WHERE contrato_id = %s", (contrato_id,)
    ).fetchone()[0]
    assert status == "aberta"


def test_valor_negativo_e_rejeitado(conn: psycopg.Connection):
    with pytest.raises(errors.CheckViolation):
        _contrato(conn, valor=-10)


def test_parcela_sem_contrato_existente_e_rejeitada(conn: psycopg.Connection):
    with pytest.raises(errors.ForeignKeyViolation):
        conn.execute(
            "INSERT INTO core.parcela (contrato_id, numero, data_vencimento, valor_parcela) "
            "VALUES (999999, 1, '2025-03-01', 100)"
        )


def test_cpf_com_formato_invalido_e_rejeitado(conn: psycopg.Connection):
    with pytest.raises(errors.CheckViolation):
        _cliente(conn, cpf="1234567890X")


def test_pagamento_precisa_de_exatamente_uma_parcela(conn: psycopg.Connection):
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "INSERT INTO core.pagamento (id_transacao_gateway, pago_em, valor, meio) "
            "VALUES ('TX1', now(), 10, 'pix')"
        )


def test_status_fora_do_dominio_e_rejeitado(conn: psycopg.Connection):
    contrato_id = _contrato(conn)
    with pytest.raises(errors.CheckViolation):
        conn.execute(
            "UPDATE core.contrato SET status = 'perdido' WHERE contrato_id = %s", (contrato_id,)
        )


def test_trigger_atualiza_updated_at(banco_migrado: str):
    with psycopg.connect(banco_migrado) as conn:
        contrato_id = _contrato(conn)
        conn.commit()
        antes = conn.execute(
            "SELECT updated_at FROM core.contrato WHERE contrato_id = %s", (contrato_id,)
        ).fetchone()[0]
        conn.commit()
        conn.execute(
            "UPDATE core.contrato SET status = 'quitado' WHERE contrato_id = %s", (contrato_id,)
        )
        conn.commit()
        depois = conn.execute(
            "SELECT updated_at FROM core.contrato WHERE contrato_id = %s", (contrato_id,)
        ).fetchone()[0]
        assert depois > antes


def test_view_de_vencidas_usa_a_data_simulada(conn: psycopg.Connection):
    contrato_id = _contrato(conn)
    vencimento = date(2025, 3, 1)
    conn.execute(
        "INSERT INTO core.parcela (contrato_id, numero, data_vencimento, valor_parcela) "
        "VALUES (%s, 1, %s, 360.00)",
        (contrato_id, vencimento),
    )
    conn.execute(
        "INSERT INTO sim.controle (chave, valor) VALUES ('ultima_data', %s) "
        "ON CONFLICT (chave) DO UPDATE SET valor = EXCLUDED.valor",
        ((vencimento + timedelta(days=12)).isoformat(),),
    )
    dias = conn.execute(
        "SELECT dias_atraso FROM core.vw_parcelas_vencidas WHERE contrato_id = %s",
        (contrato_id,),
    ).fetchone()[0]
    resumo = conn.execute(
        "SELECT dias_atraso, saldo_vencido FROM core.vw_resumo_contrato WHERE contrato_id = %s",
        (contrato_id,),
    ).fetchone()
    assert dias == 12
    assert resumo[0] == 12
    assert float(resumo[1]) == 360.00
