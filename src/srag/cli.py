import argparse
import hashlib
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

from srag import relatorio
from srag.agente import PROMPT, AgenteSRAG
from srag.auditoria import Auditoria
from srag.carga import carregar
from srag.config import TEMPO_LIMITE_LLM, TENTATIVAS_LLM, UFS, Config
from srag.ferramentas import criar_ferramentas
from srag.guardrails import validar_foco
from srag.metricas import RepositorioSRAG
from srag.modelos import Evidencias
from srag.noticias import criar_buscador


def _criar_llm(modelo: str):
    try:
        return init_chat_model(modelo, timeout=TEMPO_LIMITE_LLM, max_retries=TENTATIVAS_LLM)
    except Exception as erro:  # modelo inválido, pacote do provedor ausente ou chave vazia
        raise ValueError(f"não foi possível iniciar o modelo {modelo!r}: {erro}") from erro


def gerar_relatorio(
    config: Config, uf: str | None, foco: str | None, usar_llm: bool = True
) -> Path:
    foco = validar_foco(foco)
    repo = RepositorioSRAG(config.banco, uf)
    pasta = config.saida / f"{datetime.now():%Y%m%d-%H%M%S}_{uf or 'BR'}"
    auditoria = Auditoria(pasta)
    buscador = criar_buscador(config.tavily_api_key)
    auditoria.registrar(
        "inicio",
        uf=uf,
        foco=foco,
        modelo=config.modelo if usar_llm else None,
        noticias=type(buscador).__name__ if usar_llm else None,
        prompt_sha256=hashlib.sha256(PROMPT.encode()).hexdigest(),
        dados=repo.origem(),
        data_base=repo.data_base,
    )

    evidencias = Evidencias()
    analise, falha = None, "execução sem LLM"
    if usar_llm:
        ferramentas = criar_ferramentas(repo, buscador, evidencias, auditoria)
        agente = AgenteSRAG(_criar_llm(config.modelo), ferramentas, evidencias, auditoria)
        analise, falha = agente.executar(uf, foco, repo.data_base)

    destino = relatorio.gerar(pasta, repo, evidencias, analise, falha)
    auditoria.registrar(
        "fim",
        com_analise=analise is not None,
        motivo_sem_analise=None if analise else falha,
        relatorio_sha256=hashlib.sha256(destino.read_bytes()).hexdigest(),
    )
    return destino


def _argumentos() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="srag", description="Relatórios sobre SRAG")
    comandos = parser.add_subparsers(dest="comando", required=True)

    carga = comandos.add_parser("carga", help="carrega um ou mais CSVs do Open DATASUS")
    carga.add_argument("csv", nargs="+", type=Path)

    rel = comandos.add_parser("relatorio", help="gera o relatório")
    rel.add_argument("--uf", type=str.upper, choices=sorted(UFS), help="padrão: Brasil")
    rel.add_argument("--foco", help="tema que merece mais atenção, ex.: 'crianças pequenas'")
    rel.add_argument("--sem-llm", action="store_true", help="só números e gráficos")
    return parser


def main() -> int:
    load_dotenv()
    args = _argumentos().parse_args()
    config = Config()
    try:
        if args.comando == "carga":
            print(carregar(args.csv, config.banco))
            return 0
        if not args.sem_llm and not config.modelo:
            raise ValueError("Defina MODELO_LLM no .env ou use --sem-llm.")
        print("Gerando o relatório. Pode levar alguns minutos.", file=sys.stderr)
        print(gerar_relatorio(config, args.uf, args.foco, usar_llm=not args.sem_llm))
        return 0
    except (ValueError, FileNotFoundError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
