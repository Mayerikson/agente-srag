import re
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from srag.noticias import Noticia

METRICAS = ("aumento_casos", "mortalidade", "uti", "vacinacao")


class Comentario(BaseModel):
    texto: str = Field(max_length=900, description="De 2 a 4 frases sobre a métrica")
    noticias: list[str] = Field(
        default_factory=list, description="Identificadores das notícias usadas, como N1"
    )


class Analise(BaseModel):
    """Entrega final do agente."""

    resumo: Comentario = Field(description="Visão geral do cenário")
    aumento_casos: Comentario
    mortalidade: Comentario
    uti: Comentario
    vacinacao: Comentario

    def _comentarios(self) -> dict[str, Comentario]:
        return {campo: getattr(self, campo) for campo in type(self).model_fields}

    def textos(self) -> dict[str, str]:
        return {campo: c.texto for campo, c in self._comentarios().items()}

    def noticias_citadas(self) -> set[str]:
        """Reúne as da lista e as escritas no meio do texto, como (N1)."""
        comentarios = self._comentarios().values()
        listadas = {n for c in comentarios for n in c.noticias}
        return listadas | {n for c in comentarios for n in re.findall(r"\bN\d+\b", c.texto)}


@dataclass
class Evidencias:
    """Tudo o que as ferramentas devolveram na execução. É a referência do revisor."""

    metricas: dict[str, dict] = field(default_factory=dict)
    consultas: list = field(default_factory=list)
    noticias: dict[str, Noticia] = field(default_factory=dict)
    noticias_atuais: set[str] = field(default_factory=set)
    buscou_noticias: bool = False

    def adicionar_noticia(self, noticia: Noticia) -> str:
        for codigo, existente in self.noticias.items():
            if existente.url == noticia.url:
                return codigo
        codigo = f"N{len(self.noticias) + 1}"
        self.noticias[codigo] = noticia
        return codigo

    def numericas(self) -> list:
        textos = [{"t": n.titulo, "r": n.resumo} for n in self.noticias.values()]
        return [self.metricas, self.consultas, textos]
