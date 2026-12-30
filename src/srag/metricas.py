"""Cálculo das métricas. Nenhum número do relatório é produzido pelo LLM."""

from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

import duckdb

from srag.config import (
    DIAS_INCOMPLETOS,
    JANELA_CRESCIMENTO_DIAS,
    MINIMO_CASOS_POR_GRUPO,
    POPULACAO_BRASIL,
    UFS,
)

DIMENSOES = ("uf", "faixa_etaria", "sexo", "agente")


@dataclass(frozen=True)
class Metrica:
    nome: str
    valor: float | None
    numerador: int
    denominador: int
    definicao: str
    ressalva: str
    complementos: dict = field(default_factory=dict)

    def como_dict(self) -> dict:
        return asdict(self) | {"unidade": "%"}


def _percentual(parte: int, total: int) -> float | None:
    return round(100 * parte / total, 1) if total else None


def _variacao(atual: int, anterior: int) -> float | None:
    return round(100 * (atual - anterior) / anterior, 1) if anterior else None


class RepositorioSRAG:
    """Consultas somente leitura, sempre parametrizadas e agregadas."""

    def __init__(self, banco: Path, uf: str | None = None):
        if uf is not None and uf not in UFS:
            raise ValueError(f"UF inválida: {uf}")
        if not banco.exists():
            raise FileNotFoundError(f"{banco} não existe. Rode `srag carga <csv>` antes.")
        self._con = duckdb.connect(str(banco), read_only=True)
        if not self._linha("SELECT count(*) FROM duckdb_tables() WHERE table_name = 'casos'")[0]:
            raise ValueError("O banco está vazio. Rode `srag carga <csv>` antes.")
        self.uf = uf
        self.data_base: date = self._linha("SELECT max(dt_digitacao) FROM casos")[0]
        self.primeira_data: date = self._linha("SELECT min(dt_sintomas) FROM casos")[0]
        self.inicio_periodo = max(self._mes_inicial(), self.primeira_data)
        self._filtro = "dt_sintomas BETWEEN $ini AND $fim AND ($uf IS NULL OR uf = $uf)"

    def _linha(self, sql: str, parametros: dict | None = None) -> tuple:
        return self._con.execute(sql, parametros or {}).fetchone()

    def _mes_inicial(self) -> date:
        """Primeiro dia do mês que abre a janela de 12 meses terminada na data-base."""
        d = self.data_base
        return date(d.year, 1, 1) if d.month == 12 else date(d.year - 1, d.month + 1, 1)

    @property
    def _periodo(self) -> dict:
        return {"ini": self.inicio_periodo, "fim": self.data_base, "uf": self.uf}

    def origem(self) -> list[dict]:
        linhas = self._con.execute("SELECT arquivo, sha256 FROM origem").fetchall()
        return [{"arquivo": a, "sha256": h} for a, h in linhas]

    def total_casos(self) -> int:
        return self._linha(f"SELECT count(*) FROM casos WHERE {self._filtro}", self._periodo)[0]

    def aumento_casos(self) -> Metrica:
        """Compara as duas janelas como eram conhecidas no fim de cada uma.

        Contar a janela anterior com tudo o que foi digitado até hoje daria a ela
        semanas a mais para receber fichas, e a taxa mostraria uma queda falsa.
        """
        janela = timedelta(days=JANELA_CRESCIMENTO_DIAS)
        corte = self.data_base - janela
        atual, anterior, anterior_completa = self._linha(
            """
            SELECT
                count(*) FILTER (dt_sintomas > $corte AND dt_sintomas <= $fim),
                count(*) FILTER (dt_sintomas > $ini AND dt_sintomas <= $corte
                                 AND dt_digitacao <= $corte),
                count(*) FILTER (dt_sintomas > $ini AND dt_sintomas <= $corte)
            FROM casos WHERE $uf IS NULL OR uf = $uf
            """,
            {"corte": corte, "fim": self.data_base, "ini": corte - janela, "uf": self.uf},
        )
        return Metrica(
            nome="Taxa de aumento de casos",
            valor=_variacao(atual, anterior),
            numerador=atual,
            denominador=anterior,
            definicao=(
                f"Variação dos casos com início de sintomas nos últimos {JANELA_CRESCIMENTO_DIAS} "
                "dias em relação aos anteriores, cada janela contada com as "
                "fichas digitadas até o último dia dela."
            ),
            ressalva="Supõe que o ritmo de digitação não mudou entre as duas janelas.",
            complementos={
                "janela_atual_inicio": (corte + timedelta(days=1)).isoformat(),
                "janela_anterior_inicio": (corte - janela + timedelta(days=1)).isoformat(),
                "casos_janela_anterior_com_fichas_atrasadas": anterior_completa,
                "variacao_sem_corrigir_atraso": _variacao(atual, anterior_completa),
            },
        )

    def mortalidade(self) -> Metrica:
        obitos, encerrados, total = self._linha(
            f"""
            SELECT count(*) FILTER (desfecho = 'obito_srag'), count(desfecho), count(*)
            FROM casos WHERE {self._filtro}
            """,
            self._periodo,
        )
        complementos = {"casos_sem_desfecho_percentual": _percentual(total - encerrados, total)}
        if self.uf is None:
            por_100_mil = 100_000 * obitos / POPULACAO_BRASIL
            complementos["obitos_por_100_mil_habitantes"] = round(por_100_mil, 2)
        return Metrica(
            nome="Taxa de mortalidade",
            valor=_percentual(obitos, encerrados),
            numerador=obitos,
            denominador=encerrados,
            definicao="Óbitos por SRAG sobre os casos com desfecho conhecido (letalidade).",
            ressalva=(
                "Casos ainda sem desfecho ficam fora da conta, então o valor pode mudar "
                "conforme as fichas são encerradas."
            ),
            complementos=complementos,
        )

    def uti(self) -> Metrica:
        em_uti, informados, internados = self._linha(
            f"""
            SELECT count(*) FILTER (uti), count(uti), count(*)
            FROM casos WHERE internado AND {self._filtro}
            """,
            self._periodo,
        )
        return Metrica(
            nome="Taxa de ocupação de UTI",
            valor=_percentual(em_uti, informados),
            numerador=em_uti,
            denominador=informados,
            definicao="Internados por SRAG que passaram por UTI, entre os que têm essa informação.",
            ressalva=(
                "É uma aproximação: a base não informa o número de leitos, portanto não mede "
                "a ocupação real das UTIs."
            ),
            complementos={
                "sem_informacao_percentual": _percentual(internados - informados, internados)
            },
        )

    def vacinacao(self) -> Metrica:
        covid, covid_info, gripe, gripe_info = self._linha(
            f"""
            SELECT count(*) FILTER (vacina_covid), count(vacina_covid),
                   count(*) FILTER (vacina_gripe), count(vacina_gripe)
            FROM casos WHERE {self._filtro}
            """,
            self._periodo,
        )
        return Metrica(
            nome="Taxa de vacinação contra covid-19",
            valor=_percentual(covid, covid_info),
            numerador=covid,
            denominador=covid_info,
            definicao="Casos com vacina contra covid-19, entre os que têm essa informação.",
            ressalva=(
                "Descreve quem adoeceu, não a cobertura vacinal da população, e não serve "
                "para medir a eficácia da vacina."
            ),
            complementos={
                "vacinados_contra_gripe_percentual": _percentual(gripe, gripe_info),
                "vacinados_contra_gripe": gripe,
                "com_informacao_vacina_gripe": gripe_info,
            },
        )

    def todas(self) -> dict[str, Metrica]:
        return {
            "aumento_casos": self.aumento_casos(),
            "mortalidade": self.mortalidade(),
            "uti": self.uti(),
            "vacinacao": self.vacinacao(),
        }

    def serie_diaria(self) -> list[dict]:
        inicio = self.data_base - timedelta(days=29)
        linhas = self._con.execute(
            """
            SELECT d::DATE, count(c.dt_sintomas)
            FROM generate_series($ini::DATE, $fim::DATE, INTERVAL 1 DAY) AS s(d)
            LEFT JOIN casos c ON c.dt_sintomas = d::DATE AND ($uf IS NULL OR c.uf = $uf)
            GROUP BY 1 ORDER BY 1
            """,
            {"ini": inicio, "fim": self.data_base, "uf": self.uf},
        ).fetchall()
        limite = self.data_base - timedelta(days=DIAS_INCOMPLETOS)
        return [{"data": d, "casos": n, "incompleto": d > limite} for d, n in linhas]

    def serie_mensal(self) -> list[dict]:
        """Doze meses, com `casos=None` nos meses que os arquivos carregados não cobrem."""
        linhas = self._con.execute(
            """
            SELECT m::DATE, count(c.dt_sintomas)
            FROM generate_series($ini::DATE, $fim::DATE, INTERVAL 1 MONTH) AS s(m)
            LEFT JOIN casos c
                ON date_trunc('month', c.dt_sintomas) = m AND ($uf IS NULL OR c.uf = $uf)
            GROUP BY 1 ORDER BY 1
            """,
            {"ini": self._mes_inicial(), "fim": self.data_base.replace(day=1), "uf": self.uf},
        ).fetchall()
        primeiro_mes = self.primeira_data.replace(day=1)
        mes_atual = self.data_base.replace(day=1)
        return [
            {
                "mes": m,
                "casos": n if m >= primeiro_mes else None,
                "incompleto": m == mes_atual or (m == primeiro_mes and self.primeira_data.day > 1),
            }
            for m, n in linhas
        ]

    def detalhar(self, dimensao: str) -> list[dict]:
        if dimensao not in DIMENSOES:
            raise ValueError(f"Dimensão inválida: {dimensao}")
        linhas = self._con.execute(
            f"""
            SELECT {dimensao}, count(*),
                   round(100.0 * count(*) / sum(count(*)) OVER (), 1),
                   round(100.0 * count(*) FILTER (desfecho = 'obito_srag')
                         / nullif(count(desfecho), 0), 1)
            FROM casos WHERE {self._filtro}
            GROUP BY 1 HAVING count(*) >= {MINIMO_CASOS_POR_GRUPO}
            ORDER BY 2 DESC
            """,
            self._periodo,
        ).fetchall()
        nomes = ("grupo", "casos", "participacao_percentual", "letalidade_percentual")
        return [dict(zip(nomes, linha, strict=True)) for linha in linhas]
