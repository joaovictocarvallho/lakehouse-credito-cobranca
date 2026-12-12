"""Determinismo e invariantes do gerador (critério de conclusão da Etapa 3)."""

from __future__ import annotations

import dataclasses
import random
from collections import Counter
from datetime import date, timedelta

import pytest

from lumen.generator.documentos import cpf_valido
from lumen.generator.linha_do_tempo import CHAVES, TABELAS, Linha, LinhaDoTempo
from lumen.generator.parametros import Parametros, carregar_parametros
from lumen.generator.simulador import Simulador, gerar_linha_do_tempo


@pytest.fixture(scope="module")
def parametros() -> Parametros:
    return dataclasses.replace(carregar_parametros(), clientes=400)


@pytest.fixture(scope="module")
def ld(parametros: Parametros) -> LinhaDoTempo:
    return gerar_linha_do_tempo(parametros)


def test_mesma_semente_gera_os_mesmos_dados(parametros: Parametros, ld: LinhaDoTempo):
    assert gerar_linha_do_tempo(parametros).assinatura() == ld.assinatura()


def test_outra_semente_gera_dados_diferentes(parametros: Parametros, ld: LinhaDoTempo):
    outra = dataclasses.replace(parametros, semente=parametros.semente + 1)
    assert gerar_linha_do_tempo(outra).assinatura() != ld.assinatura()


def test_cada_contrato_tem_todas_as_parcelas(ld: LinhaDoTempo):
    por_contrato: dict[int, list[int]] = {}
    for linha in ld.tabelas["parcela"].values():
        por_contrato.setdefault(linha.campos["contrato_id"], []).append(linha.campos["numero"])
    for contrato_id, contrato in ld.tabelas["contrato"].items():
        numeros = sorted(por_contrato[contrato_id])
        assert numeros == list(range(1, contrato.campos["qtd_parcelas"] + 1))


def test_chaves_estrangeiras_existem_e_nascem_antes(ld: LinhaDoTempo):
    """Garante que a carga diária nunca insere um filho antes do pai."""
    referencias = {
        "contrato": [("cliente_id", "cliente"), ("produto_id", "produto")],
        "parcela": [("contrato_id", "contrato")],
        "acordo": [("contrato_id", "contrato")],
        "parcela_acordo": [("acordo_id", "acordo")],
        "pagamento": [("parcela_id", "parcela"), ("parcela_acordo_id", "parcela_acordo")],
        "acao_cobranca": [("contrato_id", "contrato"), ("assessoria_id", "assessoria")],
    }
    for tabela, refs in referencias.items():
        for linha in ld.tabelas[tabela].values():
            for coluna, pai in refs:
                pk = linha.campos[coluna]
                if pk is None:
                    continue
                assert pk in ld.tabelas[pai], f"{tabela}.{coluna}={pk} sem pai"
                assert ld.tabelas[pai][pk].registro <= linha.registro


def test_mudancas_nunca_antecedem_o_registro(ld: LinhaDoTempo):
    for tabela in TABELAS:
        for linha in ld.tabelas[tabela].values():
            assert all(quando >= linha.registro for quando, _ in linha.mudancas)


def test_pagamentos_sao_coerentes(ld: LinhaDoTempo):
    parcelas = ld.tabelas["parcela"]
    contratos = ld.tabelas["contrato"]
    for pagamento in ld.tabelas["pagamento"].values():
        campos = pagamento.campos
        pago = campos["pago_em"].date()
        if campos["parcela_id"] is not None:
            contrato = contratos[parcelas[campos["parcela_id"]].campos["contrato_id"]]
            assert pago >= contrato.campos["data_contratacao"]
            assert campos["valor"] == parcelas[campos["parcela_id"]].campos["valor_parcela"]


def test_pagamento_registrado_no_dia_ou_depois(ld: LinhaDoTempo):
    atrasados = 0
    for pagamento in ld.tabelas["pagamento"].values():
        dia_pago = pagamento.campos["pago_em"].date()
        # pago_em está em UTC; o dia local de pagamento pode ser o anterior
        assert (pagamento.registro - dia_pago).days >= -1
        atrasados += pagamento.registro > dia_pago
    assert atrasados > 0  # a sujeira de registro tardio existe


def test_parcela_paga_tem_pagamento(ld: LinhaDoTempo, parametros: Parametros):
    pagas = {
        e["parcela_id"]
        for e in ld.linhas_ate("parcela", parametros.data_fim)
        if e["status"] == "paga"
    }
    com_pagamento = {
        linha.campos["parcela_id"]
        for linha in ld.tabelas["pagamento"].values()
        if linha.campos["parcela_id"] is not None
    }
    assert pagas <= com_pagamento


def test_acordos_respeitam_desconto_e_carencia(ld: LinhaDoTempo, parametros: Parametros):
    carencia = parametros.acordos["carencia_dias"]
    parcelas_por_contrato: dict[int, list[date]] = {}
    for linha in ld.tabelas["parcela"].values():
        parcelas_por_contrato.setdefault(linha.campos["contrato_id"], []).append(
            linha.campos["data_vencimento"]
        )
    for acordo in ld.tabelas["acordo"].values():
        campos = acordo.campos
        assert campos["valor_acordado"] <= campos["valor_divida"]
        primeiro_vencimento = min(parcelas_por_contrato[campos["contrato_id"]])
        assert (campos["data_acordo"] - primeiro_vencimento).days >= carencia


def test_soma_das_parcelas_do_acordo_bate_com_o_acordado(ld: LinhaDoTempo):
    soma: Counter = Counter()
    for linha in ld.tabelas["parcela_acordo"].values():
        soma[linha.campos["acordo_id"]] += linha.campos["valor"]
    for acordo_id, acordo in ld.tabelas["acordo"].items():
        assert soma[acordo_id] == acordo.campos["valor_acordado"]


def test_sujeira_injetada_esta_presente(ld: LinhaDoTempo):
    gateways = Counter(p.campos["id_transacao_gateway"] for p in ld.tabelas["pagamento"].values())
    assert any(v > 1 for v in gateways.values()), "deveria haver pagamento duplicado"
    cidades = {c.campos["cidade"] for c in ld.tabelas["cliente"].values()}
    assert any(c != c.strip() or c.isupper() for c in cidades), "deveria haver grafia variante"


def test_cpfs_sao_validos_e_unicos(ld: LinhaDoTempo):
    cpfs = [c.campos["cpf"] for c in ld.tabelas["cliente"].values()]
    assert len(cpfs) == len(set(cpfs))
    assert all(cpf_valido(c) for c in cpfs)


def test_chaves_sao_sequenciais(ld: LinhaDoTempo):
    for tabela in ("cliente", "contrato", "parcela", "pagamento"):
        chaves = sorted(ld.tabelas[tabela])
        assert chaves == list(range(1, len(chaves) + 1)), CHAVES[tabela]


def test_regua_cortada_pelo_fim_do_horizonte_nao_vira_default(parametros: Parametros):
    """Bug corrigido: o fim da simulação não pode ser confundido com régua esgotada."""
    simulador = Simulador(parametros)
    contrato = Linha(1, parametros.data_fim - timedelta(days=90), {"contrato_id": 1})
    vencimento = parametros.data_fim - timedelta(days=10)

    pagamento, cortada = simulador._regua(
        random.Random(0), contrato, vencimento, set(), 2, pode_pagar=False
    )
    assert pagamento is None
    assert cortada

    pagamento, cortada = simulador._regua(
        random.Random(0), contrato, parametros.data_inicio, set(), 2, pode_pagar=False
    )
    assert pagamento is None
    assert not cortada  # régua inteira executada sem pagamento: aí sim é default
