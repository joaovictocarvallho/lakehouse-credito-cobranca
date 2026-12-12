"""Dados pessoais FICTÍCIOS: CPF, telefone, e-mail e cidade.

Nada aqui corresponde intencionalmente a pessoas reais. Mesmo assim, o
projeto trata esses campos como dados pessoais (pseudonimização na silver).
"""

from __future__ import annotations

import random
import re
import unicodedata

# Cidades reais (fatos públicos) usadas só como local de residência fictício.
# (cidade, UF, DDD, peso)
CIDADES: tuple[tuple[str, str, int, float], ...] = (
    ("São Paulo", "SP", 11, 0.20),
    ("Rio de Janeiro", "RJ", 21, 0.12),
    ("Belo Horizonte", "MG", 31, 0.06),
    ("Salvador", "BA", 71, 0.05),
    ("Fortaleza", "CE", 85, 0.05),
    ("Brasília", "DF", 61, 0.05),
    ("Curitiba", "PR", 41, 0.04),
    ("Recife", "PE", 81, 0.04),
    ("Porto Alegre", "RS", 51, 0.04),
    ("Manaus", "AM", 92, 0.03),
    ("Belém", "PA", 91, 0.03),
    ("Goiânia", "GO", 62, 0.03),
    ("Campinas", "SP", 19, 0.03),
    ("São Luís", "MA", 98, 0.02),
    ("Maceió", "AL", 82, 0.02),
    ("Natal", "RN", 84, 0.02),
    ("João Pessoa", "PB", 83, 0.02),
    ("Florianópolis", "SC", 48, 0.02),
    ("Vitória", "ES", 27, 0.02),
    ("Niterói", "RJ", 21, 0.02),
    ("São Gonçalo", "RJ", 21, 0.02),
    ("Duque de Caxias", "RJ", 21, 0.02),
    ("Guarulhos", "SP", 11, 0.02),
    ("Teresina", "PI", 86, 0.02),
    ("Campo Grande", "MS", 67, 0.02),
)


def _digito_cpf(digitos: list[int]) -> int:
    peso_inicial = len(digitos) + 1
    soma = sum(d * p for d, p in zip(digitos, range(peso_inicial, 1, -1), strict=True))
    resto = (soma * 10) % 11
    return 0 if resto == 10 else resto


def gerar_cpf(rng: random.Random) -> str:
    """CPF aleatório com dígitos verificadores válidos (11 dígitos, sem máscara)."""
    while True:
        base = [rng.randint(0, 9) for _ in range(9)]
        if len(set(base)) > 1:  # evita 000.000.000-xx e afins
            break
    d1 = _digito_cpf(base)
    d2 = _digito_cpf([*base, d1])
    return "".join(map(str, [*base, d1, d2]))


def cpf_valido(cpf: str) -> bool:
    if not re.fullmatch(r"\d{11}", cpf) or len(set(cpf)) == 1:
        return False
    digitos = [int(c) for c in cpf]
    return _digito_cpf(digitos[:9]) == digitos[9] and _digito_cpf(digitos[:10]) == digitos[10]


def gerar_telefone(rng: random.Random, ddd: int, mal_formatado: bool) -> str:
    numero = f"9{rng.randint(1000, 9999)}{rng.randint(1000, 9999)}"
    if not mal_formatado:
        return f"({ddd}) {numero[:5]}-{numero[5:]}"
    # problemas típicos de campo legado
    return rng.choice(
        [
            f"{ddd}{numero}",  # só dígitos
            f"({ddd}) {numero[:4]}-{numero[5:]}",  # um dígito a menos
            f"+55 {ddd} {numero}",  # formato internacional
        ]
    )


def _sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def variante_de_grafia(rng: random.Random, cidade: str) -> str:
    """Grafias inconsistentes, como acontece em cadastros digitados à mão."""
    return rng.choice(
        [
            _sem_acentos(cidade),
            cidade.upper(),
            f" {cidade.lower()}",
            f"{_sem_acentos(cidade).upper()} ",
        ]
    )


def gerar_email(nome: str, cliente_id: int) -> str:
    """E-mail no domínio reservado example.com (RFC 2606): nunca é de alguém."""
    slug = re.sub(r"[^a-z]+", ".", _sem_acentos(nome).lower()).strip(".")
    return f"{slug}.{cliente_id}@example.com"
