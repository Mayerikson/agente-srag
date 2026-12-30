import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Protocol
from urllib.parse import urlparse

import feedparser
import httpx

from srag.config import FONTES_CONFIAVEIS

MAX_NOTICIAS = 6
_TIMEOUT = 15


@dataclass(frozen=True)
class Noticia:
    titulo: str
    url: str
    fonte: str
    data: date | None
    resumo: str = ""


class BuscadorNoticias(Protocol):
    def buscar(self, termos: str, inicio: date, fim: date) -> list[Noticia]: ...


def fonte_confiavel(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == f or host.endswith(f".{f}") for f in FONTES_CONFIAVEIS)


def limpar(texto: str, limite: int) -> str:
    sem_tags = re.sub(r"<[^>]+>", " ", unescape(texto or ""))
    return " ".join(sem_tags.split())[:limite]


class GoogleNoticias:
    """RSS público, sem chave. Devolve só o título das matérias."""

    URL = "https://news.google.com/rss/search"

    def buscar(self, termos: str, inicio: date, fim: date) -> list[Noticia]:
        consulta = f"{termos} after:{inicio.isoformat()} before:{fim.isoformat()}"
        resposta = httpx.get(
            self.URL,
            params={"q": consulta, "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"},
            timeout=_TIMEOUT,
            follow_redirects=True,
        )
        resposta.raise_for_status()

        noticias = []
        for item in feedparser.parse(resposta.content).entries:
            fonte = item.get("source", {})
            if not fonte_confiavel(fonte.get("href", "")) or not item.link.startswith("https://"):
                continue
            publicado = item.get("published_parsed")
            noticias.append(
                Noticia(
                    titulo=limpar(item.title, 200).removesuffix(f" - {fonte.get('title', '')}"),
                    url=item.link,
                    fonte=limpar(fonte.get("title", ""), 60),
                    data=(
                        datetime.fromtimestamp(calendar.timegm(publicado)).date()
                        if publicado
                        else None
                    ),
                )
            )
        return noticias[:MAX_NOTICIAS]


class Tavily:
    """Precisa de chave. Devolve também um trecho da matéria."""

    URL = "https://api.tavily.com/search"

    def __init__(self, chave: str):
        self._chave = chave

    def buscar(self, termos: str, inicio: date, fim: date) -> list[Noticia]:
        resposta = httpx.post(
            self.URL,
            headers={"Authorization": f"Bearer {self._chave}"},
            json={
                "query": termos,
                "topic": "news",
                "start_date": inicio.isoformat(),
                "end_date": fim.isoformat(),
                "include_domains": list(FONTES_CONFIAVEIS),
                "max_results": MAX_NOTICIAS,
            },
            timeout=_TIMEOUT,
        )
        resposta.raise_for_status()
        return [
            Noticia(
                titulo=limpar(r["title"], 200),
                url=r["url"],
                fonte=urlparse(r["url"]).hostname or "",
                data=_ler_data(r.get("published_date")),
                resumo=limpar(r.get("content", ""), 600),
            )
            for r in resposta.json().get("results", [])
            if fonte_confiavel(r["url"])
        ]


def _ler_data(texto: str | None) -> date | None:
    if not texto:
        return None
    try:
        return parsedate_to_datetime(texto).date()
    except ValueError:
        try:
            return date.fromisoformat(texto[:10])
        except ValueError:
            return None


def criar_buscador(tavily_api_key: str) -> BuscadorNoticias:
    return Tavily(tavily_api_key) if tavily_api_key else GoogleNoticias()
