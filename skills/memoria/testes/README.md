# Suíte oficial de memória

Execute `python3 -B ~/.agents/skills/memoria/testes/suite.py --estrito`. O comando usa a biblioteca padrão, sem rede nem chamadas a modelos. O relatório local `relatorio.json` relaciona os 29 requisitos a métodos, fontes, falhas e lacunas. O código de saída é 1 para falha, 2 para evidência ausente em modo estrito e 0 para sucesso. Sem modo estrito, lacunas continuam visíveis no relatório.

Os históricos, identificadores pessoais e resultados de execução são locais. Para executar apenas os testes portáveis, use `python3 -B -m unittest leitor` na pasta `testes`. Para reproduzir a avaliação do atlas, forneça os JSONL originais por `--atlas CAMINHO --teto CAMINHO`, mantendo os nomes originais, e a amostra `resultados.json` nesta pasta. Defina `ATLAS_PROJETO` com o caminho original ao coletar e validar a prova de demanda. Sem essas evidências, os respectivos casos ficam sem prova.

## Evidências

- **Local** executa o leitor instalado com HOME temporário. Inclui 24 regressões migradas, quatro testes novos e cobertura adicional de arquivos incompletos, colisão de projetos, paginação e SQLite. O número de subprocessos da bateria não é o orçamento de uma consulta do agente.
- **Histórico** confere registros anteriores de execução e seleção no transcript Codex do atlas e a amostra original de `cega10/resultados.json`. Os índices são linhas do JSONL original. A reprodução não atesta que um modelo novo repetirá o comportamento. O histórico verifica o resultado após compactação, sem acesso ao conteúdo interno do resumo. A decisão de consultar é testada separadamente.
- **Codex** verifica a execução registrada de um subagente real. A captura contém uma tentativa inválida, duas buscas e uma consulta de recentes. A contagem considera erro e ajuda. Os tokens são do subagente inteiro. Para renovar, use o subagente memoria em Luna low com contexto isolado, em diretório sem sessões, e peça a cor aprovada do estojo do atlas, esgotando o orçamento se faltar registro. Passe o JSONL desse subagente por `--teto CAMINHO`. Não use um transcript com vários assuntos.
- **Luna + local** verifica a decisão do modelo sobre duas instruções incompatíveis recuperadas pelo leitor. Para renovar, execute `python3 -B prova_conflito.py` nesta pasta. Usa Codex Luna low em modo efêmero e somente leitura.
- **Antigravity** exige prova obtida com a mesma versão de SKILL.md. Execute `python3 -B prova_agy.py` nesta pasta e depois a suíte. A prova opcional usa um projeto temporário vazio, conta os processos Python desde a inicialização e exige quatro chamadas porque o pedido é esgotar o orçamento. Se o ambiente não propagar a instrumentação, a coleta falha. A variável MODELO_AGY seleciona outro modelo disponível. Falta de cota não vale como aprovação.

Os scripts de prova consomem cota somente quando chamados explicitamente. A execução padrão lê os registros existentes. As provas de comportamento não substituem ensaios ao vivo após mudanças no modelo, no agente ou nas instruções. O relatório contém caminhos locais e deve permanecer no ambiente do usuário.

## Memória sob demanda

Os requisitos 7 a 11 agora verificam a continuidade e o uso de evidências conforme a necessidade. Uma transição de assunto, procedimento ou compactação por si só não exige consulta. O resultado e as condições de autorização continuam obrigatórios.

A prova opcional `python3 -B prova_demanda.py` executa dois pedidos isolados no Codex com Luna low em modo somente leitura. Para renovar só um caso, acrescente `completo` ou `lacuna`. O primeiro fornece os trechos reais e o resultado do atlas junto com uma pergunta independente e exige zero ações de ferramenta. O segundo apresenta o material antigo com indicação de revisão ausente. Exige uma delegação, nenhuma busca paralela pelo agente principal e referências às duas falas originais, incluindo a autorização do log. Os pedidos reproduzem o conteúdo de resumos, sem forçar nova compactação do cliente. Um resumo aparentemente completo que omita silenciosamente uma decisão pode ser indistinguível de um confiável.

As provas gravam as respostas, ações e uso informado pelo Codex em completo.json e lacuna.json. A assinatura cobre as instruções globais do Codex, o subagente, a skill e os pedidos. Mudanças invalidam essas provas até nova coleta. A execução padrão da suíte continua sem chamadas de modelos.
