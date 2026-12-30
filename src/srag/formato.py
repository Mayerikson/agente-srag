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


def padronizar(texto: str) -> str:
    """Põe ponto de milhar e datas no formato brasileiro. Preserva anos."""
    texto = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", r"\3/\2/\1", texto)
    return re.sub(
        r"(?<![\w.,/])(?!(?:19|20)\d{2}\b)\d{4,}(?![.,/]?\d)",
        lambda n: inteiro(int(n.group())),
        texto,
    )


def sem_citacao_no_texto(codigos: list[str], texto: str) -> list[str]:
    return [c for c in codigos if not re.search(rf"\b{c}\b", texto)]
