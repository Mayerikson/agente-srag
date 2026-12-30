import duckdb
import pytest

from srag.carga import carregar
from srag.metricas import RepositorioSRAG


def test_arquivo_ausente_nao_cria_banco(tmp_path):
    banco = tmp_path / "srag.duckdb"
    with pytest.raises(FileNotFoundError, match="arquivo não encontrado"):
        carregar([tmp_path / "nao_existe.csv"], banco)
    assert not banco.exists()


def test_banco_vazio_tem_mensagem_clara(tmp_path):
    banco = tmp_path / "srag.duckdb"
    duckdb.connect(str(banco)).close()
    with pytest.raises(ValueError, match="srag carga"):
        RepositorioSRAG(banco)
