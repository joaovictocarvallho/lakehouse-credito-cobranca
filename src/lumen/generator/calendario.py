"""Datas de negócio, dinheiro e matemática financeira."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from zoneinfo import ZoneInfo

import holidays
from dateutil.relativedelta import relativedelta

FUSO_NEGOCIO = ZoneInfo("America/Sao_Paulo")
CENTAVO = Decimal("0.01")


@lru_cache(maxsize=32)
def _feriados(ano: int) -> holidays.HolidayBase:
    return holidays.country_holidays("BR", years=ano)


def eh_dia_util(dia: date) -> bool:
    return dia.weekday() < 5 and dia not in _feriados(dia.year)


def proximo_dia_util(dia: date) -> date:
    """O próprio dia, se útil; senão o próximo dia útil (regra comum de vencimento)."""
    while not eh_dia_util(dia):
        dia += timedelta(days=1)
    return dia


def somar_meses(dia: date, meses: int) -> date:
    """Soma meses tratando fim de mês (31/01 + 1 mês = 28 ou 29/02)."""
    return dia + relativedelta(months=meses)


def dinheiro(valor: float | Decimal) -> Decimal:
    return Decimal(str(valor)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def valor_parcela_price(principal: float, taxa_am: float, n: int) -> Decimal:
    """Parcela fixa da Tabela Price: P * i / (1 - (1 + i) ** -n)."""
    if taxa_am == 0:
        return dinheiro(principal / n)
    return dinheiro(principal * taxa_am / (1 - (1 + taxa_am) ** -n))


def momento_utc(dia: date, hora: int, minuto: int) -> datetime:
    """Um horário local de negócio convertido para UTC (como o banco guarda)."""
    local = datetime.combine(dia, time(hora, minuto), tzinfo=FUSO_NEGOCIO)
    return local.astimezone(UTC)


def meses_entre(inicio: date, fim: date) -> int:
    delta = relativedelta(fim, inicio)
    return delta.years * 12 + delta.months
