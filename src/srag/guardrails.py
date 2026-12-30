"""Verificações em código, na entrada, nas notícias e no texto final do LLM."""

import re
import unicodedata
from collections.abc import Iterable

from srag.modelos import METRICAS, Analise, Evidencias

MAX_FOCO = 150

_INJECAO = re.compile(
    r"ignor\w+ (?:\w+ ){0,4}(?:instruc|regra|instruction|rule)"
    r"|(?:disregard|forget|esqueca) (?:\w+ ){0,4}(?:instruc|regra|instruction|rule)"
    r"|system prompt|prompt do sistema|developer mode"
    r"|(?:voce agora e|you are now|aja como|act as)\b"
)
_CONDUTA_MEDICA = re.compile(
    r"\b(?:voce deve|deve-se|recomend\w+(?:-se)?|sugere-se) (?:\w+ ){0,3}"
    r"(?:tomar|administrar|suspender)\b"
    r"|\b\d+(?:[.,]\d+)?\s?(?:mg|mcg|ml)\b"
    r"|\bposologia\b"
)
_LINK = re.compile(r"https?://|www\.|\]\(")
_DATAS = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{4}-\d{2}-\d{2}\b|\b20[12]\d\b")
_TAXA_POR_100_MIL = re.compile(r"\bpor 100 mil\b")
# Ignora o 19 de "covid-19" e os dígitos de "H1N1", mas lê o 4,1 de "-4,1%".
_NUMERO = re.compile(r"(?<![\w.,])(?<![^\W\d]-)\d+(?:[.,]\d+)*")


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def tem_injecao(texto: str) -> bool:
    return bool(_INJECAO.search(_normalizar(texto)))


def validar_foco(foco: str | None) -> str | None:
    if not foco or not foco.strip():
        return None
    foco = " ".join(foco.split())
    if len(foco) > MAX_FOCO:
        raise ValueError(f"O foco deve ter no máximo {MAX_FOCO} caracteres.")
    if tem_injecao(foco):
        raise ValueError("O foco contém instruções para o modelo e foi recusado.")
    return foco


def _ler_numero(texto: str) -> float:
    """Lê no formato brasileiro: 1.234,5. Ponto só é decimal se não separar milhar."""
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", texto):
        texto = texto.replace(".", "")
    try:
        return float(texto)
    except ValueError:
        return float("nan")


def _numeros_do_texto(texto: str) -> list[tuple[str, float]]:
    texto = _TAXA_POR_100_MIL.sub(" ", _DATAS.sub(" ", texto))
    return [(n, _ler_numero(n)) for n in _NUMERO.findall(texto)]


def _numeros_da_evidencia(valor: object) -> Iterable[float]:
    if isinstance(valor, bool) or valor is None:
        return
    if isinstance(valor, int | float):
        yield abs(float(valor))
    elif isinstance(valor, str):
        yield from (n for _, n in _numeros_do_texto(valor))
    elif isinstance(valor, dict):
        for item in valor.values():
            yield from _numeros_da_evidencia(item)
    elif isinstance(valor, list | tuple):
        for item in valor:
            yield from _numeros_da_evidencia(item)


def _numeros_sem_origem(texto: str, permitidos: set[float]) -> list[str]:
    def tem_origem(escrito: str, numero: float) -> bool:
        casas = len(escrito.split(",")[1]) if "," in escrito else 0
        return any(abs(round(p, casas) - numero) < 1e-9 for p in permitidos)

    return [n for n, valor in _numeros_do_texto(texto) if not tem_origem(n, valor)]


def _vacina_trocada(texto: str, evidencias: Evidencias) -> list[str]:
    """Cada percentual precisa estar na mesma frase que o nome da sua vacina."""
    metrica = evidencias.metricas.get("vacinacao", {})
    gripe = metrica.get("complementos", {}).get("vacinados_contra_gripe_percentual")
    esperados = (
        ("covid-19", metrica.get("valor"), r"covid"),
        ("gripe", gripe, r"gripe|influenza"),
    )
    frases = re.split(r"(?<=[.!?])\s+", _normalizar(texto))
    problemas = []
    for vacina, valor, nome in esperados:
        if valor is None:
            continue
        com_valor = [f for f in frases if valor in {n for _, n in _numeros_do_texto(f)}]
        if not com_valor or not all(re.search(nome, f) for f in com_valor):
            escrito = str(valor).replace(".", ",")
            problemas.append(
                f"vacinacao: informe {escrito}% como vacinação contra {vacina}, na mesma frase."
            )
    return problemas


def revisar(analise: Analise, evidencias: Evidencias) -> list[str]:
    """Devolve os problemas encontrados. Lista vazia significa aprovado."""
    problemas = []

    faltando = [m for m in METRICAS if m not in evidencias.metricas]
    if faltando:
        problemas.append(f"Consulte antes de entregar: {', '.join(faltando)}.")
    if not evidencias.buscou_noticias:
        problemas.append("Busque notícias antes de entregar.")

    citadas = analise.noticias_citadas()
    desconhecidas = sorted(citadas - evidencias.noticias.keys())
    if desconhecidas:
        problemas.append(f"Notícias citadas que não existem: {', '.join(desconhecidas)}.")
    if evidencias.noticias and not citadas:
        problemas.append("Cite ao menos uma das notícias encontradas.")
    if evidencias.noticias_atuais and not citadas & evidencias.noticias_atuais:
        opcoes = ", ".join(sorted(evidencias.noticias_atuais))
        problemas.append(f"resumo: diga como está a situação hoje, com a data, citando: {opcoes}.")

    problemas += _vacina_trocada(analise.vacinacao.texto, evidencias)
    uti = _normalizar(analise.uti.texto)
    if "ocupacao de uti" in uti and "leitos" not in uti:
        problemas.append("uti: explique que a taxa não mede a ocupação real dos leitos.")

    permitidos = set(_numeros_da_evidencia(evidencias.numericas()))
    for campo, texto in analise.textos().items():
        sem_origem = _numeros_sem_origem(texto, permitidos)
        if sem_origem:
            problemas.append(f"{campo}: números sem origem nas consultas: {', '.join(sem_origem)}.")
        if _LINK.search(texto):
            problemas.append(f"{campo}: não inclua links, use os identificadores das notícias.")
        if _CONDUTA_MEDICA.search(_normalizar(texto)):
            problemas.append(f"{campo}: remova orientação de tratamento.")
    return problemas
