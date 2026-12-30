import json
import os
from datetime import UTC, datetime
from pathlib import Path


def ocultar_chaves(texto: str) -> str:
    """Remove as chaves de API do ambiente que um provedor possa repetir na mensagem de erro."""
    for nome, valor in os.environ.items():
        if nome.endswith("_API_KEY") and valor:
            texto = texto.replace(valor, "[chave oculta]")
    return texto


class Auditoria:
    """Uma linha JSON por evento, gravada na hora, para sobreviver a uma falha no meio."""

    def __init__(self, pasta: Path):
        pasta.mkdir(parents=True, exist_ok=True)
        self.caminho = pasta / "auditoria.jsonl"

    def registrar(self, evento: str, **dados) -> None:
        linha = {"quando": datetime.now(UTC).isoformat(timespec="milliseconds"), "evento": evento}
        with self.caminho.open("a", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(linha | dados, ensure_ascii=False, default=str) + "\n")
