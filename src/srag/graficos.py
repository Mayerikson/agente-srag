from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

from srag.formato import inteiro

COMPLETO, INCOMPLETO = "#2a78d6", "#a9c9ef"
TEXTO, TEXTO_SUAVE, GRADE = "#1f1f1f", "#666666", "#e6e6e6"
MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()


def _barras(rotulos: list[str], serie: list[dict], titulo: str, legendas: tuple[str, str]):
    fig, ax = plt.subplots(figsize=(10, 4.2), dpi=150)
    cores = [INCOMPLETO if p["incompleto"] else COMPLETO for p in serie]
    ax.bar(rotulos, [p["casos"] or 0 for p in serie], color=cores, width=0.78)
    ax.set_title(titulo, loc="left", fontsize=13, color=TEXTO, pad=30)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: inteiro(v)))
    ax.grid(axis="y", color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(GRADE)
    ax.tick_params(length=0, colors=TEXTO_SUAVE, labelsize=9)
    ax.legend(
        handles=[
            Patch(color=cor, label=texto)
            for cor, texto in zip((COMPLETO, INCOMPLETO), legendas, strict=True)
        ],
        loc="lower left",
        bbox_to_anchor=(-0.01, 1.0),
        ncols=2,
        frameon=False,
        fontsize=9,
        labelcolor=TEXTO_SUAVE,
    )
    return fig, ax


def _salvar(fig, destino: Path) -> None:
    fig.tight_layout()
    fig.savefig(destino)
    plt.close(fig)


def grafico_diario(serie: list[dict], destino: Path) -> None:
    rotulos = [f"{p['data']:%d/%m}" for p in serie]
    fig, ax = _barras(
        rotulos,
        serie,
        "Casos de SRAG por dia de início dos sintomas, últimos 30 dias",
        ("Maior parte já registrada", "Ainda recebendo muitas fichas"),
    )
    ax.set_xticks(range(0, len(rotulos), 3))
    _salvar(fig, destino)


def grafico_mensal(serie: list[dict], destino: Path) -> None:
    rotulos = [f"{MESES[p['mes'].month - 1]}/{p['mes']:%y}" for p in serie]
    fig, ax = _barras(
        rotulos,
        serie,
        "Casos de SRAG por mês de início dos sintomas, últimos 12 meses",
        ("Mês inteiro", "Mês parcial"),
    )
    for posicao, ponto in enumerate(serie):
        sem_dados = ponto["casos"] is None
        ax.annotate(
            "sem\ndados" if sem_dados else inteiro(ponto["casos"]),
            (posicao, ponto["casos"] or 0),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            fontsize=8 if sem_dados else 9,
            color=TEXTO_SUAVE if sem_dados else TEXTO,
        )
    _salvar(fig, destino)
