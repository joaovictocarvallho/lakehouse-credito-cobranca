"""Configuração do projeto lida de variáveis de ambiente e do arquivo .env.

Os nomes seguem as variáveis padrão do libpq (PGHOST, PGPORT...), para que
psql, DBeaver e o código usem a mesma configuração.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ_PROJETO = Path(__file__).resolve().parents[2]


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=RAIZ_PROJETO / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    pghost: str = "localhost"
    pgport: int = 5432
    pguser: str = "lumen"
    pgpassword: SecretStr = SecretStr("")
    pgdatabase: str = "lumen"

    lumen_lake_path: Path = RAIZ_PROJETO / "data" / "lake"
    lumen_ingestao_lookback_min: int = 10
    pseudonimizacao_salt: SecretStr | None = None

    def conninfo(self, dbname: str | None = None) -> str:
        """Monta a string de conexão do psycopg sem expor a senha em logs."""
        partes = {
            "host": self.pghost,
            "port": str(self.pgport),
            "user": self.pguser,
            "dbname": dbname or self.pgdatabase,
        }
        senha = self.pgpassword.get_secret_value()
        if senha:
            partes["password"] = senha
        return " ".join(f"{k}={v}" for k, v in partes.items())


@lru_cache
def obter_configuracao() -> Configuracao:
    return Configuracao()
