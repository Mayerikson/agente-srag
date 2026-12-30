# Agente de relatórios sobre SRAG

Prova de conceito para a Indicium HealthCare. Um agente consulta os dados de internação por Síndrome Respiratória Aguda Grave (SRAG) do Open DATASUS, busca notícias e gera um relatório com quatro métricas, dois gráficos e comentários sobre o cenário.

- [Diagrama da arquitetura (PDF)](docs/arquitetura.pdf)
- [Exemplo de relatório](exemplos/relatorio.md)

## Como rodar

Requer Python 3.11 ou mais recente.

```bash
python -m venv .venv && source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env                                # preencha o modelo e a chave

srag carga caminho/INFLUD25.csv
srag relatorio                                      # Brasil
srag relatorio --uf SP --foco "crianças pequenas"
srag relatorio --sem-llm                            # só números e gráficos
```

O CSV não está no repositório: baixe em [Open DATASUS](https://dadosabertos.saude.gov.br/dataset/srag-2019-a-2026). Cada execução cria uma pasta em `saida/` com `relatorio.md`, os dois gráficos e `auditoria.jsonl`.

O modelo é escolhido em `MODELO_LLM`, no formato `provedor:modelo`. Para usar o Gemini, que tem plano gratuito, instale o pacote dele e ajuste o `.env`:

```bash
pip install langchain-google-genai
```

```
MODELO_LLM=google_genai:gemini-3.8-flash
GOOGLE_API_KEY=sua-chave
```

## Como funciona

1. **Carga.** Lê 13 das 194 colunas, padroniza e grava um banco DuckDB sem identificação.
2. **Orquestrador.** O LLM decide quais ferramentas chamar e escreve os comentários.
3. **Ferramentas.** `consultar_metrica`, `consultar_serie`, `detalhar_casos` e `buscar_noticias`.
4. **Revisor.** Código que aprova a análise ou devolve ao orquestrador com a lista de problemas.
5. **Relatório.** Junta os comentários aprovados aos valores e gráficos, que saem direto do banco.

### Decisões de arquitetura

| Decisão | Motivo | Custo |
|---|---|---|
| Um agente só, em LangGraph | A tarefa é curta. O grafo deixa explícitos os limites e o ciclo de revisão. | Menos paralelismo do que com vários agentes |
| O LLM não escreve SQL | As métricas têm regras que um SQL gerado poderia errar sem avisar. Consultas fixas são testáveis e impedem o acesso a registros individuais. | O agente só responde ao que as ferramentas cobrem |
| O LLM não preenche os valores | Um erro do modelo não altera a tabela nem os gráficos. | Mudar o relatório exige mudar o código |
| DuckDB | Lê o CSV em segundos e não exige servidor. | Não serve para muitos usuários gravando ao mesmo tempo |
| Sem RAG vetorial | As notícias são buscadas na hora e cabem no contexto. | Não há histórico de notícias |

## Métricas

Valores da base de 26/06/2025, para o Brasil.

| Métrica | Cálculo | Valor |
|---|---|---|
| Aumento de casos | Casos dos últimos 28 dias contra os 28 anteriores | -4,1% |
| Mortalidade | Óbitos por SRAG ÷ casos com desfecho conhecido | 8,0% |
| UTI | Internados que passaram por UTI ÷ internados com essa informação | 29,3% |
| Vacinação | Casos vacinados ÷ casos com essa informação | 76,1% (covid-19) e 32,1% (gripe) |

### Atraso de digitação

As fichas chegam ao sistema dias depois dos sintomas: metade em até 7 dias, 81% em até 15. Por isso, os dias mais recentes sempre parecem ter menos casos.

Comparar as duas janelas diretamente daria uma queda de 36,3%, em grande parte causada por fichas que ainda não chegaram. O cálculo usa a data de digitação para contar cada janela como ela era conhecida no seu último dia. Assim, as duas ficam igualmente incompletas, e a variação é de -4,1%.

O resultado depende do tamanho da janela. Com 14 dias, a mesma conta dá -30,2%. A janela de 28 dias cobre quatro semanas inteiras e é menos sensível a feriados e mutirões de digitação. O método supõe que o ritmo de digitação é parecido nas duas janelas.

### O que a base não permite medir

- **Ocupação de UTI.** Não há número de leitos. O valor é a proporção de internados que passaram por UTI. A ocupação real exigiria os leitos do CNES e as datas de saída da UTI, que faltam em cerca de metade desses casos.
- **Vacinação da população.** A base só tem quem adoeceu. A cobertura real está nos dados do Programa Nacional de Imunizações.
- **Mortalidade populacional.** O valor principal é letalidade. No recorte nacional, o relatório traz também óbitos por 100 mil habitantes, com a população estimada pelo IBGE para 2025.
- **Doze meses de histórico.** O arquivo de 2025 começa em 29/12/2024. O gráfico mensal marca como "sem dados" os meses que faltam. Para completar, carregue também o arquivo de 2024: `srag carga INFLUD24.csv INFLUD25.csv`.

### Tratamento dos dados

- "Ignorado" (código 9) e vazio não entram nos denominadores.
- Idades em dias ou meses viram a faixa "0 a 1".
- Datas são lidas em `AAAA-MM-DD` e `DD/MM/AAAA`.
- Fichas repetidas entre arquivos são removidas pelo número da notificação.
- Fichas sem data de sintomas ou de digitação são descartadas. Neste arquivo, nenhuma.

## Guardrails

| Onde | O que faz |
|---|---|
| Entrada | Só aceita UFs válidas. Limita o tamanho do foco e recusa instruções para o modelo. |
| Ferramentas | Argumentos restritos a listas fechadas, banco somente leitura e limite de 20 consultas. |
| Notícias | Aceita só domínios de uma lista e descarta textos com sinais de injeção de prompt. |
| Saída | Recusa números que não apareceram nas consultas, notícias inexistentes, links e orientação de tratamento. Exige que cada percentual de vacinação esteja junto da vacina certa e que o texto cite a situação atual. |
| Falha | Após três recusas, ou se o LLM não responder, publica só os números e informa o motivo. |

Limites conhecidos: fora da vacinação, a checagem confirma que o número existe nas consultas, não que foi usado na frase certa. Também não verifica se a notícia sustenta o que a frase diz. Os filtros de injeção e de conduta médica usam padrões de texto e não pegam tudo. Os comentários ainda precisam de leitura humana.

## Governança e transparência

`auditoria.jsonl` registra uma linha por evento, gravada na hora:

- modelo, hash do prompt e hash dos arquivos de dados;
- cada decisão do LLM, com ferramentas chamadas, argumentos e tokens;
- o resultado de cada consulta e as notícias bloqueadas;
- cada revisão, com os motivos da recusa;
- o hash do relatório final.

Com isso, dá para conferir os números dos comentários contra as consultas da mesma execução.

## Dados sensíveis

A base é pública, mas trata da saúde de pessoas, um dado sensível pela LGPD.

- Data de nascimento, município, unidade de saúde e ocupação não são lidos.
- O número da notificação serve só para remover duplicatas e não é gravado.
- A idade é guardada em faixas.
- O LLM recebe apenas totais. O detalhamento omite grupos com menos de 10 casos.
- Banco, CSV e `.env` ficam fora do Git.

## Notícias

Sem chave, a busca usa o RSS do Google Notícias, que traz só títulos. Com `TAVILY_API_KEY`, usa a Tavily, que traz trechos e dá mais base para os comentários.

O agente busca em dois períodos: a época dos dados, para explicar as métricas, e os últimos 45 dias, para situar o leitor. A separação evita explicar números de junho de 2025 com notícias de hoje.

## Testes

```bash
pytest
ruff check .
```

Os testes usam dados fictícios e um LLM roteirizado, sem rede nem chave. Cobrem as métricas, os guardrails, a busca de notícias e o ciclo completo do agente.

## O que observei nos testes

O exemplo foi gerado com o gemini-3.5-flash-lite e notícias da Tavily, sem edição.
O revisor recusou a primeira versão porque faltava a ressalva da UTI.

Na leitura do texto, encontrei falhas que o revisor não pega:
- a explicação para a diferença entre a métrica e a notícia N3 foi inventada pelo modelo;
- a frase sobre vacinação cita a N1, mas o trecho não fala de vacina;
- a N12 é uma página de busca, não uma matéria.

## Uso de IA no desenvolvimento

O código, os testes, o diagrama e a documentação foram desenvolvidos com o Claude.
Eu configurei os serviços, executei o agente com o Gemini e a Tavily e usei os
resultados para orientar as correções registradas no histórico.

## Próximos passos

- Cruzar com o CNES e com os dados de vacinação para medir ocupação e cobertura reais.
- Estimar os casos ainda não digitados (nowcasting).
- Avaliar os comentários com um conjunto de casos revisado por epidemiologistas.
