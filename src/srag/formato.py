import re


def inteiro(valor: float) -> str:
    return f"{valor:,.0f}".replace(",", ".")


def decimal(valor: float | None, casas: int = 1) -> str:
    if valor is None:
        return "sem dados"
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def texto_seguro(texto: str) -> str:
    """Neutraliza marcação em texto que vem do LLM ou de sites."""
    return re.sub(r"([\\`*_\[\]<>|!#])", r"\\\1", " ".join(texto.split()))
