"""Convenções da camada bronze: caminhos, run_id e gravação atômica.

Regras da bronze:
- somente acréscimo: um arquivo nunca é editado depois de escrito;
- particionada por data de ingestão (a data lógica da execução);
- um arquivo por execução (`run_id`), o que torna a repetição idempotente;
- gravação atômica: escreve num temporário e renomeia, então um leitor
  nunca vê um arquivo pela metade.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from lumen.config import obter_configuracao


def novo_run_id() -> str:
    """Identificador de execução ordenável no tempo: 20261212T153000Z_a1b2c3."""
    return f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}_{uuid.uuid4().hex[:6]}"


def raiz_lake(raiz: Path | None = None) -> Path:
    return Path(raiz) if raiz else Path(obter_configuracao().lumen_lake_path)


def particao_bronze(
    fonte: str, entidade: str, data_execucao: date, raiz: Path | None = None
) -> Path:
    return (
        raiz_lake(raiz)
        / "bronze"
        / fonte
        / entidade
        / f"ingestion_date={data_execucao.isoformat()}"
    )


def gravar_atomico(destino: Path, conteudo: bytes) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(f".{destino.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        with open(temporario, "wb") as arquivo:
            arquivo.write(conteudo)
            arquivo.flush()
            os.fsync(arquivo.fileno())
        os.replace(temporario, destino)
    finally:
        temporario.unlink(missing_ok=True)


def gravar_metadados(destino: Path, metadados: dict[str, Any]) -> None:
    gravar_atomico(
        destino, json.dumps(metadados, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    )


def sha256(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()
