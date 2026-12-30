import csv
from datetime import date

import pytest

from srag.carga import COLUNAS, carregar
from srag.metricas import RepositorioSRAG

PADRAO = {
    "DT_SIN_PRI": "2025-06-20",
    "DT_DIGITA": "2025-06-25",
    "SG_UF_NOT": "SP",
    "CS_SEXO": "F",
    "NU_IDADE_N": "70",
    "TP_IDADE": "3",
    "HOSPITAL": "1",
    "UTI": "2",
    "VACINA": "2",
    "VACINA_COV": "1",
    "CLASSI_FIN": "1",
    "EVOLUCAO": "1",
}


@pytest.fixture
def criar_repo(tmp_path):
    def _criar(linhas: list[dict], uf: str | None = None) -> RepositorioSRAG:
        arquivo = tmp_path / "srag.csv"
        with arquivo.open("w", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(
                f, [*COLUNAS, "DT_NASC"], delimiter=";", quoting=csv.QUOTE_ALL
            )
            escritor.writeheader()
            for i, linha in enumerate(linhas):
                escritor.writerow({"NU_NOTIFIC": str(i), "DT_NASC": "1955-01-01"} | PADRAO | linha)
        banco = tmp_path / "srag.duckdb"
        carregar([arquivo], banco)
        return RepositorioSRAG(banco, uf)

    return _criar


@pytest.fixture
def repo(criar_repo):
    """Data-base em 30/06/2025: 20 casos na janela atual e 10 na anterior."""
    atuais = [{"DT_SIN_PRI": "2025-06-20", "DT_DIGITA": "2025-06-30"}] * 20
    anteriores = [{"DT_SIN_PRI": "2025-05-20", "DT_DIGITA": "2025-05-25"}] * 10
    repo = criar_repo(atuais + anteriores)
    assert repo.data_base == date(2025, 6, 30)
    return repo
