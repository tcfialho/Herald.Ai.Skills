# Validação da fast-search

A partir de `~/.agents/skills/fast-search`, use `python3 -B -m unittest discover -s tests` para os testes funcionais. Para medir as buscas locais reais de configuração e comparar registros do Codex, use `python3 -B tests/benchmark.py --before ARQUIVO --after ARQUIVO`. O relatório é `tests/benchmark.json`. Nenhum comando chama modelos.

A referência é a instalação local em 11/12/2026. Se a instalação mudar, confira os caminhos apontados como ausentes ou extras antes de atualizar o conjunto esperado. O tempo local inclui o início do Python. A duração do agente vai de task_started a task_complete. O total sem cache é a diferença entre entrada e entrada em cache. O custo monetário não é inferido.

Para comparar novas execuções, use `--before ARQUIVO --after ARQUIVO` com os JSONL de subagentes Codex isolados, uma tarefa por arquivo. O pedido de referência foi “Localize somente caminhos reais de configs dos subagentes memoria, instruções globais e skills memoria para Claude, Codex, Antigravity em ~. Informe symlinks. Só leitura, conciso.” O avaliador espera caminhos absolutos entre crases na resposta final. A resposta antiga foi enviada separadamente e não pode ser pontuada automaticamente. Os testes locais também conferem destinos de links.

A busca por configuração cobre locais padrão, inclusive os diretórios ocultos dos agentes. Para instalações não convencionais, pesquise também as raízes indicadas pelo usuário. A opção de metadados mostra a primeira linha e a contagem por arquivo entre as correspondências retornadas. Use `-m 0` para contagens completas.
