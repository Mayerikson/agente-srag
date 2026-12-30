import os
from dataclasses import dataclass, field
from pathlib import Path

UFS = frozenset(
    "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
)

# Estimativa do IBGE para 1º/07/2025. Usada só no recorte nacional.
POPULACAO_BRASIL = 213_421_037

JANELA_CRESCIMENTO_DIAS = 28
# 80% das fichas são digitadas em até 15 dias após os sintomas.
DIAS_INCOMPLETOS = 15
MINIMO_CASOS_POR_GRUPO = 10

MAX_CHAMADAS_FERRAMENTA = 20
MAX_REVISOES = 3
TEMPO_LIMITE_LLM = 90  # segundos por tentativa
TENTATIVAS_LLM = 2

FONTES_CONFIAVEIS = (
    "gov.br",
    "fiocruz.br",
    "butantan.gov.br",
    "ebc.com.br",
    "paho.org",
    "who.int",
    "g1.globo.com",
    "oglobo.globo.com",
    "folha.uol.com.br",
    "estadao.com.br",
    "cnnbrasil.com.br",
    "bbc.com",
)


@dataclass(frozen=True)
class Config:
    banco: Path = Path("dados/srag.duckdb")
    saida: Path = Path("saida")
    modelo: str = field(default_factory=lambda: os.getenv("MODELO_LLM", ""))
    tavily_api_key: str = field(default_factory=lambda: os.getenv("TAVILY_API_KEY", ""), repr=False)
