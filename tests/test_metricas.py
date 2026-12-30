from datetime import date

import pytest


def test_aumento_ignora_fichas_que_chegaram_depois_da_janela(criar_repo):
    atuais = [{"DT_SIN_PRI": "2025-06-20", "DT_DIGITA": "2025-06-30"}] * 12
    anteriores = [{"DT_SIN_PRI": "2025-05-20", "DT_DIGITA": "2025-05-25"}] * 10
    atrasadas = [{"DT_SIN_PRI": "2025-05-20", "DT_DIGITA": "2025-06-29"}] * 10
    metrica = criar_repo(atuais + anteriores + atrasadas).aumento_casos()

    assert metrica.valor == 20.0
    assert metrica.complementos["variacao_sem_corrigir_atraso"] == -40.0


def test_aumento_sem_janela_anterior_nao_divide_por_zero(criar_repo):
    assert criar_repo([{}]).aumento_casos().valor is None


def test_mortalidade_considera_so_casos_com_desfecho(criar_repo):
    desfechos = ["1", "1", "2", "3", "9", ""]
    metrica = criar_repo([{"EVOLUCAO": d} for d in desfechos]).mortalidade()

    assert (metrica.numerador, metrica.denominador, metrica.valor) == (1, 4, 25.0)


def test_uti_exclui_ignorados_e_nao_internados(criar_repo):
    linhas = [{"UTI": "1"}, {"UTI": "2"}, {"UTI": "9"}, {"UTI": "1", "HOSPITAL": "2"}]
    metrica = criar_repo(linhas).uti()

    assert (metrica.numerador, metrica.denominador) == (1, 2)


def test_filtro_por_uf(criar_repo):
    repo = criar_repo([{"SG_UF_NOT": "SP"}] * 3 + [{"SG_UF_NOT": "RJ"}], uf="RJ")
    assert repo.total_casos() == 1
    assert "obitos_por_100_mil_habitantes" not in repo.mortalidade().complementos


def test_serie_diaria_tem_30_dias_e_soma_os_casos(repo):
    serie = repo.serie_diaria()
    assert len(serie) == 30
    assert serie[-1]["data"] == date(2025, 6, 30)
    assert sum(p["casos"] for p in serie) == 20
    assert serie[-1]["incompleto"] and not serie[0]["incompleto"]


def test_serie_mensal_distingue_zero_de_sem_dados(repo):
    serie = repo.serie_mensal()
    assert [p["mes"] for p in serie][:1] == [date(2024, 7, 1)]
    assert len(serie) == 12
    assert [p["casos"] for p in serie] == [None] * 10 + [10, 20]


def test_detalhe_omite_grupos_pequenos(criar_repo):
    repo = criar_repo([{"SG_UF_NOT": "SP"}] * 10 + [{"SG_UF_NOT": "RR"}] * 9)
    assert [g["grupo"] for g in repo.detalhar("uf")] == ["SP"]


def test_detalhe_recusa_coluna_desconhecida(repo):
    with pytest.raises(ValueError):
        repo.detalhar("1; DROP TABLE casos")


def test_banco_nao_guarda_identificacao(repo):
    colunas = {c[0] for c in repo._con.execute("DESCRIBE casos").fetchall()}
    assert not colunas & {"NU_NOTIFIC", "DT_NASC", "idade", "ID_MUNICIP"}


def test_carga_remove_duplicatas_e_le_data_antiga(criar_repo):
    antiga = {"NU_NOTIFIC": "1", "DT_SIN_PRI": "20/06/2025", "DT_DIGITA": "25/06/2025"}
    repo = criar_repo([antiga, antiga, {"NU_NOTIFIC": "2", "DT_SIN_PRI": ""}])
    assert repo.total_casos() == 1
