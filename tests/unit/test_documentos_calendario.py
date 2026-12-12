import random
from datetime import date
from decimal import Decimal

from lumen.generator.calendario import (
    eh_dia_util,
    momento_utc,
    proximo_dia_util,
    somar_meses,
    valor_parcela_price,
)
from lumen.generator.documentos import (
    cpf_valido,
    gerar_cpf,
    gerar_email,
    gerar_telefone,
    variante_de_grafia,
)


def test_cpfs_gerados_sao_validos():
    rng = random.Random(1)
    assert all(cpf_valido(gerar_cpf(rng)) for _ in range(500))


def test_cpf_com_digito_errado_e_invalido():
    assert cpf_valido("52998224725")  # exemplo clássico de CPF válido
    assert not cpf_valido("52998224724")
    assert not cpf_valido("11111111111")
    assert not cpf_valido("529.982.247-25")


def test_telefone_bem_e_mal_formatado():
    rng = random.Random(2)
    assert gerar_telefone(rng, 11, mal_formatado=False).startswith("(11) 9")
    mal = gerar_telefone(rng, 11, mal_formatado=True)
    assert not mal.startswith("(11) 9") or len(mal) != 15


def test_email_usa_dominio_reservado():
    assert gerar_email("Ana Júlia Souza", 7) == "ana.julia.souza.7@example.com"


def test_variante_de_grafia_e_a_mesma_cidade_sem_acento_e_caixa():
    rng = random.Random(3)
    variante = variante_de_grafia(rng, "São Paulo")
    assert variante != "São Paulo"
    assert variante.strip().lower() in {"são paulo", "sao paulo"}


def test_vencimento_cai_no_proximo_dia_util():
    assert not eh_dia_util(date(2025, 12, 25))  # Natal
    assert proximo_dia_util(date(2025, 12, 25)) == date(2025, 12, 26)
    assert proximo_dia_util(date(2025, 3, 15)) == date(2025, 3, 17)  # sábado -> segunda


def test_somar_meses_trata_fim_de_mes():
    assert somar_meses(date(2025, 1, 31), 1) == date(2025, 2, 28)


def test_parcela_price():
    # 1.000 a 2% a.m. em 12x: parcela conhecida de 94,56
    assert valor_parcela_price(1000, 0.02, 12) == Decimal("94.56")
    assert valor_parcela_price(1200, 0, 12) == Decimal("100.00")


def test_horario_de_negocio_vira_utc():
    momento = momento_utc(date(2026, 1, 15), 9, 30)
    assert momento.utcoffset().total_seconds() == 0
    assert (momento.hour, momento.minute) == (12, 30)  # Brasília é UTC-3
