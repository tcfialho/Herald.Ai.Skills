---
name: model-debate
description: Debate em rodadas entre Claude, Codex e agy para chegar a uma conclusão sustentada por dados — causa de um problema, decisão de projeto, revisão de uma mudança arriscada. Use quando o usuário pedir debate, consenso, "discute com o codex e o agy", "quero a opinião dos dois" ou escrutínio de uma conclusão. Não use para revisão simples de diff nem para uma única segunda opinião.
---

# Debate entre modelos

Claude lidera: monta o dossiê, escreve os prompts, roda os testes e decide. Codex e agy são revisores, só leitura. O script cuida da execução em paralelo, dos arquivos e das travas.

**Regra central: concordar sem dado novo não vale como prova.** Três modelos lendo o mesmo log podem errar juntos.

## Dossiê

Uma pasta de trabalho fora de `/tmp` (ex.: `~/Documents/poc/<assunto>/`), com os dados crus em `raw/`: logs inteiros, configuração, código relevante, linha do tempo das mudanças e o relato do usuário **marcado como testemunho**. Sem segredos. O que é interpretação sua fica fora de `raw/`.

## Rodadas

Para cada rodada, escreva `rodadaN/prompt.md` e execute. Leva minutos; não mexa no dossiê enquanto roda:

```bash
python3 ~/.agents/skills/model-debate/scripts/debate.py --dir <dossiê> --round N [--extra-dir <código>]...
```

O resultado sai em JSON e as respostas ficam em `rodadaN/codex.md` e `agy.md`:
- `ok`: todos responderam (na rodada 1) ou votaram (da 2 em diante).
- `incomplete`: alguém faltou, não deu veredito ou deu mais de um. Repita só ele com `--only <revisor> --overwrite`.
- `files_changed`: um arquivo mudou durante a rodada. Confira a lista antes de usar as respostas; o agy não roda em sandbox.
- `refused`: a rodada não podia começar; o motivo vem junto.

- **Rodada 1 — independente.** O prompt traz o problema e as perguntas, e **não** traz a sua hipótese, nem a de outro modelo. Peça fato separado de inferência, ranking de causas ou opções, e o que refutaria cada uma.
- **Rodada 2 — adversarial.** Apresente a sua conclusão com as evidências e peça para **derrubá-la**: variável confundida, falha de método, alternativa melhor, efeito colateral da correção. Aponte para as respostas da rodada 1.
- **Rodada 3 em diante — dado novo.** Rode primeiro os testes que os revisores exigiram e registre em `rodadaN/novos_dados.md`, para cada objeção: o teste, o resultado e onde está o dado. O script recusa a rodada sem esse arquivo, mas não avalia o conteúdo: a honestidade dele é sua. Um teste inviável também entra ali, com o motivo.

Para decisão de projeto, "dado novo" pode ser protótipo, medição, trecho de código ou documentação oficial que responda à objeção.

## Entre as rodadas

1. Leia as respostas inteiras e confira no código ou nos dados cada afirmação que muda a decisão.
2. Objeção correta muda a sua posição, e isso é dito ao usuário. Objeção errada é respondida com evidência, não com maioria.
3. Revisor ausente, com erro ou sem veredito **não conta como voto**.

## Quando parar

- **Consenso:** os dois revisores votaram, nenhum discorda, as ressalvas foram resolvidas ou declaradas, e os testes exigidos foram feitos. Com um revisor só, é segunda opinião, não consenso.
- **Divergência:** após a rodada 4, ou quando não há teste que separe as posições. Entregue as posições, o ponto exato do desacordo e a sua decisão.

## Resposta ao usuário

Conclusão, o dado que a sustenta, o que cada revisor mudou nela e o que continua sem prova. Diga "3 de 3" só com três participantes presentes.
