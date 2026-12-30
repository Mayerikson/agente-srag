from datetime import date

import httpx
import pytest

from srag import noticias
from srag.noticias import GoogleNoticias, Tavily, fonte_confiavel

RSS = """<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>SRAG em alta - Fiocruz</title><link>https://news.google.com/a</link>
<pubDate>Thu, 12 Jun 2025 10:00:00 GMT</pubDate>
<source url="https://portal.fiocruz.br">Fiocruz</source></item>
<item><title>Cura milagrosa - Blog</title><link>https://news.google.com/b</link>
<source url="https://fiocruz.br.exemplo.com">Blog</source></item>
</channel></rss>"""
INTERVALO = (date(2025, 6, 1), date(2025, 6, 30))


def _responder(monkeypatch, metodo, **resposta):
    pedido = httpx.Request(metodo.upper(), "https://teste")
    enviados = {}

    def falso(url, **kwargs):
        enviados.update(kwargs)
        return httpx.Response(200, request=pedido, **resposta)

    monkeypatch.setattr(noticias.httpx, metodo, falso)
    return enviados


def test_google_filtra_fontes_e_datas(monkeypatch):
    enviados = _responder(monkeypatch, "get", text=RSS)
    (unica,) = GoogleNoticias().buscar("SRAG", *INTERVALO)

    assert unica.titulo == "SRAG em alta"
    assert unica.data == date(2025, 6, 12)
    assert "after:2025-06-01 before:2025-06-30" in enviados["params"]["q"]


def test_tavily_limpa_html(monkeypatch):
    item = {
        "title": "SRAG",
        "url": "https://agenciabrasil.ebc.com.br/x",
        "content": "<b>Casos</b>  sobem",
        "published_date": "Thu, 12 Jun 2025 10:00:00 GMT",
    }
    _responder(monkeypatch, "post", json={"results": [item]})
    (unica,) = Tavily("chave").buscar("SRAG", *INTERVALO)

    assert unica.resumo == "Casos sobem"
    assert unica.data == date(2025, 6, 12)


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://www.gov.br/saude", True),
        ("https://fiocruz.br.golpe.com", False),
        ("https://naofiocruz.br", False),
        ("", False),
    ],
)
def test_fonte_confiavel(url, esperado):
    assert fonte_confiavel(url) is esperado
