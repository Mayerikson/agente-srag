"""Lê os CSVs do SIVEP-Gripe e grava só as colunas necessárias, já sem identificação."""

import hashlib
from pathlib import Path

import duckdb

# NU_NOTIFIC entra apenas para remover duplicatas e não é gravado.
# Data de nascimento, município, unidade de saúde e ocupação nem são lidos.
COLUNAS = (
    "NU_NOTIFIC DT_SIN_PRI DT_DIGITA SG_UF_NOT CS_SEXO NU_IDADE_N TP_IDADE HOSPITAL UTI "
    "VACINA VACINA_COV CLASSI_FIN EVOLUCAO"
).split()

_CRIAR_CASOS = """
CREATE OR REPLACE TABLE casos AS
WITH tipado AS (
    SELECT
        NU_NOTIFIC,
        CAST(try_strptime(left(DT_SIN_PRI, 10), ['%Y-%m-%d', '%d/%m/%Y']) AS DATE) AS dt_sintomas,
        CAST(try_strptime(left(DT_DIGITA, 10), ['%Y-%m-%d', '%d/%m/%Y']) AS DATE) AS dt_digitacao,
        SG_UF_NOT AS uf,
        CASE CS_SEXO WHEN 'M' THEN 'Masculino' WHEN 'F' THEN 'Feminino' ELSE 'Ignorado' END AS sexo,
        CASE WHEN TP_IDADE IN ('1', '2') THEN 0
             WHEN TP_IDADE = '3' THEN TRY_CAST(NU_IDADE_N AS INTEGER) END AS idade,
        HOSPITAL = '1' AS internado,
        CASE UTI WHEN '1' THEN TRUE WHEN '2' THEN FALSE END AS uti,
        CASE VACINA WHEN '1' THEN TRUE WHEN '2' THEN FALSE END AS vacina_gripe,
        CASE VACINA_COV WHEN '1' THEN TRUE WHEN '2' THEN FALSE END AS vacina_covid,
        CASE CLASSI_FIN
            WHEN '1' THEN 'Influenza'
            WHEN '2' THEN 'Outro vírus respiratório'
            WHEN '3' THEN 'Outro agente'
            WHEN '4' THEN 'Não especificado'
            WHEN '5' THEN 'Covid-19'
            ELSE 'Em investigação' END AS agente,
        CASE EVOLUCAO
            WHEN '1' THEN 'cura'
            WHEN '2' THEN 'obito_srag'
            WHEN '3' THEN 'obito_outras' END AS desfecho
    FROM bruto
)
SELECT
    dt_sintomas, dt_digitacao, uf, sexo,
    CASE WHEN idade IS NULL OR idade NOT BETWEEN 0 AND 120 THEN 'Ignorada'
         WHEN idade < 2 THEN '0 a 1'
         WHEN idade < 5 THEN '2 a 4'
         WHEN idade < 15 THEN '5 a 14'
         WHEN idade < 50 THEN '15 a 49'
         WHEN idade < 65 THEN '50 a 64'
         ELSE '65 ou mais' END AS faixa_etaria,
    coalesce(internado, FALSE) AS internado,
    uti, vacina_gripe, vacina_covid, agente, desfecho
FROM tipado
WHERE dt_sintomas IS NOT NULL AND dt_digitacao IS NOT NULL
QUALIFY row_number() OVER (PARTITION BY NU_NOTIFIC ORDER BY dt_digitacao DESC) = 1
"""


def _sha256(caminho: Path) -> str:
    with caminho.open("rb") as arquivo:
        return hashlib.file_digest(arquivo, "sha256").hexdigest()


def _inserir_csv(con: duckdb.DuckDBPyConnection, csv: Path) -> None:
    lista = ", ".join(COLUNAS)
    consulta = (
        f"INSERT INTO bruto SELECT {lista} FROM read_csv(?, delim=';', quote='\"', "
        "header=true, all_varchar=true, encoding='{}')"
    )
    try:
        con.execute(consulta.format("utf-8"), [str(csv)])
    except duckdb.InvalidInputException:
        # Os arquivos mais antigos do DATASUS vêm em latin-1.
        con.execute(consulta.format("latin-1"), [str(csv)])


def carregar(csvs: list[Path], banco: Path) -> dict:
    ausentes = [str(c) for c in csvs if not c.is_file()]
    if ausentes:
        raise FileNotFoundError(f"arquivo não encontrado: {', '.join(ausentes)}")
    banco.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(banco)) as con:
        con.execute(f"CREATE TEMP TABLE bruto ({', '.join(f'{c} VARCHAR' for c in COLUNAS)})")
        for csv in csvs:
            _inserir_csv(con, csv)
        con.execute(_CRIAR_CASOS)
        con.execute("CREATE OR REPLACE TABLE origem (arquivo VARCHAR, sha256 VARCHAR)")
        con.executemany("INSERT INTO origem VALUES (?, ?)", [(c.name, _sha256(c)) for c in csvs])

        lidas = con.execute("SELECT count(*) FROM bruto").fetchone()[0]
        gravadas = con.execute("SELECT count(*) FROM casos").fetchone()[0]
    return {"linhas_lidas": lidas, "linhas_gravadas": gravadas, "descartadas": lidas - gravadas}
