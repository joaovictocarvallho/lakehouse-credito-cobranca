import pyarrow as pa
import pytest

from lumen.ingestion.postgres_incremental import tipo_arrow


@pytest.mark.parametrize(
    ("tipo_pg", "precisao", "escala", "esperado"),
    [
        ("bigint", None, None, pa.int64()),
        ("smallint", None, None, pa.int16()),
        ("numeric", 14, 2, pa.decimal128(14, 2)),
        ("numeric", 6, 4, pa.decimal128(6, 4)),
        ("character", None, None, pa.string()),
        ("date", None, None, pa.date32()),
        ("timestamp with time zone", None, None, pa.timestamp("us", tz="UTC")),
    ],
)
def test_mapeamento_de_tipos(tipo_pg, precisao, escala, esperado):
    assert tipo_arrow(tipo_pg, precisao, escala) == esperado


def test_dinheiro_nunca_vira_float():
    assert not pa.types.is_floating(tipo_arrow("numeric", 14, 2))


def test_tipo_desconhecido_falha_explicitamente():
    with pytest.raises(ValueError, match="sem mapeamento"):
        tipo_arrow("jsonb", None, None)
