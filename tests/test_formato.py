from srag.formato import padronizar, sem_citacao_no_texto


def test_padronizar_milhar_e_data():
    entrada = "Foram 30747 casos desde 2025-05-30 e 9885 óbitos em 2025."
    assert padronizar(entrada) == "Foram 30.747 casos desde 30/05/2025 e 9.885 óbitos em 2025."


def test_padronizar_nao_altera_o_que_ja_esta_certo():
    texto = "Variação de -4,1%, com 53.476 casos até 26/06/2025."
    assert padronizar(texto) == texto


def test_nao_repete_citacao_que_ja_esta_no_texto():
    assert sem_citacao_no_texto(["N1", "N10"], "Goiás decretou emergência (N10).") == ["N1"]
