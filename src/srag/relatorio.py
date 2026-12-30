import re
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

from srag import formato
from srag.graficos import grafico_diario, grafico_mensal
from srag.metricas import RepositorioSRAG
from srag.modelos import Analise, Evidencias


def _ambiente() -> Environment:
    env = Environment(
        loader=PackageLoader("srag"),
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
        autoescape=False,  # a saída é Markdown; texto externo passa pelo filtro `seguro`
    )
    env.filters |= {
        "inteiro": formato.inteiro,
        "decimal": formato.decimal,
        "seguro": formato.texto_seguro,
        "padronizar": formato.padronizar,
        "sem_citacao_em": formato.sem_citacao_no_texto,
    }
    return env


def gerar(
    pasta: Path,
    repo: RepositorioSRAG,
    evidencias: Evidencias,
    analise: Analise | None,
    motivo_sem_analise: str | None,
) -> Path:
    grafico_diario(repo.serie_diaria(), pasta / "casos_diarios.png")
    mensal = repo.serie_mensal()
    grafico_mensal(mensal, pasta / "casos_mensais.png")

    citadas = analise.noticias_citadas() if analise else set()
    texto = (
        _ambiente()
        .get_template("relatorio.md.j2")
        .render(
            repo=repo,
            metricas=repo.todas(),
            analise=analise,
            motivo=motivo_sem_analise,
            noticias={k: n for k, n in evidencias.noticias.items() if k in citadas},
            meses_sem_dados=sum(p["casos"] is None for p in mensal),
            gerado_em=datetime.now(),
        )
    )
    destino = pasta / "relatorio.md"
    texto = re.sub(r"\n{3,}", "\n\n", texto).rstrip() + "\n"
    destino.write_text(texto, encoding="utf-8")
    return destino
