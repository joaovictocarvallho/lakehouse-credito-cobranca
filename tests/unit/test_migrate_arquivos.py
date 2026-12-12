from pathlib import Path

import pytest

from lumen.db.migrate import ErroMigracao, listar_migracoes


def test_migracoes_do_projeto_estao_em_ordem_e_sem_lacunas():
    versoes = [m.versao for m in listar_migracoes()]
    assert versoes == list(range(1, len(versoes) + 1))


def test_nome_invalido_e_recusado(tmp_path: Path):
    (tmp_path / "V001__ok.sql").write_text("select 1;")
    (tmp_path / "002_sem_prefixo.sql").write_text("select 1;")
    with pytest.raises(ErroMigracao, match="inválido"):
        listar_migracoes(tmp_path)


def test_versao_repetida_e_recusada(tmp_path: Path):
    (tmp_path / "V001__a.sql").write_text("select 1;")
    (tmp_path / "V001__b.sql").write_text("select 2;")
    with pytest.raises(ErroMigracao, match="repetidas"):
        listar_migracoes(tmp_path)


def test_checksum_muda_quando_o_arquivo_muda(tmp_path: Path):
    arquivo = tmp_path / "V001__a.sql"
    arquivo.write_text("select 1;")
    antes = listar_migracoes(tmp_path)[0].checksum
    arquivo.write_text("select 2;")
    assert listar_migracoes(tmp_path)[0].checksum != antes
