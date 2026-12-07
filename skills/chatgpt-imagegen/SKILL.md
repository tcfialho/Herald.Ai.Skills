---
name: chatgpt-imagegen
description: "Gera imagens (ícones, stickers, ilustrações, mascotes, fotos de perfil, retratos, alegorias, fundos, banners) pelo ImageGen do chatgpt.com logado no navegador (CDP), sem gastar token de geração, e faz o pós-tratamento preciso por script: recorte de folhas em vários itens, fundo transparente sem franja, peso visual igual, cor de texto por token do design system, tamanho final exato, prévia montada pelo próprio app e julgamento comparativo codex+agy. Use sempre que precisar CRIAR ou VARIAR qualquer imagem raster — a IA CLI não tem gerador de imagem próprio."
---

# chatgpt-imagegen

O chatgpt.com gera de graça; quem gasta token é você ao OLHAR imagens e ao ler saídas longas. Tudo aqui existe para acertar cedo, olhar pouco e confiar no JSON.

Raiz da skill: `S=~/.claude/skills/chatgpt-imagegen` (scripts em `$S/scripts/`) (saída = 1 linha JSON; qualquer erro, inclusive de argumento = `{"error"}` e código 1). Conexão com o navegador reaproveitada de `play-publish/scripts/cdp.mjs` (não duplique).
| Script | Faz |
|---|---|
| `chatgpt-image.mjs` | Gera no chatgpt.com e baixa o PNG (40–100 s). Detecta erro do site e tenta de novo 1x. |
| `imgtool.py` | `cut` (recorta folha), `matte` (1 objeto), `norm` (peso igual entre lotes), `fit` (tamanho exato), `palette` (cor dominante e token mais próximo), `contact` (folha de revisão/referência), `clean` (tira resíduo do chroma de PNGs já recortados sem re-amostrar). |
| `app-render.mjs` | Monta uma cena com o PRÓPRIO código do app (texto, borda, filtros) numa aba própria e salva PNG recortado pelo elemento. `--serve <raiz>` (arquivos estáticos) ou `--url <app rodando>` (dev server/modo demo, quando o app só funciona pelo build/bundler). |
| `judge.mjs` | Julgamento comparativo REF × anterior × nova pelo codex; devolve só as notas. |

Receitas por projeto (comandos exatos, prompt vencedor, tokens, specs, o que já deu errado) ficam em `~/.claude/skills/chatgpt-imagegen/references/projetos/<projeto>/README.md` — ficam só na máquina (fora do Git); liste a pasta para ver quais existem. Modelos de prompt genéricos: `references/modelos-de-prompt.md`.

## Regras de economia (obrigatórias)
- NUNCA tire screenshot do chatgpt.com nem leia a página; o JSON do script basta.
- NUNCA abra (Read) imagem em tamanho cheio. Olhe só UMA folha pequena por rodada (`contact --cols 4 --cell 150` ou a prévia do `app-render` reduzida a ≤ 700 px).
- Vários itens pequenos = UMA geração em folha de grade (até 4×4) e recorte por script. Nunca uma geração por ícone.
- O texto do prompt vai INTEIRO para o gerador: nada de notas para quem escreve (o ChatGPT obedece até observação entre parênteses).
- Prompt sempre em arquivo (`--prompt-file`), versionado ao lado do resultado (`prompt_v1.txt` → `folha_v1.png` → `v1/`).
- Leia só `issues`/`warnings` do JSON; se vazios, não inspecione arquivo por arquivo.
- Pasta de trabalho: `.temp/<assunto>/` do projeto (nunca /tmp). Nunca sobrescreva uma versão aprovada; versões lado a lado.

## Pré-requisitos
Skill `play-publish` instalada (fornece `cdp.mjs`); Chromium/Chrome com `--remote-debugging-port=9222`, logado no chatgpt.com (nunca --headless, nunca feche o navegador). Conferir: `node $S/scripts/chatgpt-image.mjs --status` → `{"loggedIn":true}`. Chat temporário NÃO tem ImageGen (o script usa chat normal). Julgamento: `codex` CLI. Um gerador por vez: não rode duas gerações em paralelo no mesmo navegador (a aba do ChatGPT é uma só).

## Fluxo

### Passo 1 — Receita e fonte da verdade
Leia a receita do projeto, se existir (`references/projetos/<projeto>/README.md`): ela já diz o que funciona e o que falhou — siga-a em vez de redescobrir. Sem receita: descubra o que o projeto renderiza por código (texto, contorno branco, sombra, moldura, máscara, recorte) e peça à IA SÓ a parte que falta. Texto/acabamento feitos pelo código do app saem idênticos aos existentes; feitos pela IA saem só "parecidos" (caso real com stickers: 76/64 → 85/84 só por essa troca). Levante também as specs do destino (proporção, tamanho, formato, fundo da tela).

### Passo 2 — Referência de estilo
Renderize os assets existentes DE VERDADE: pelo app (`app-render.mjs` com uma cena que desenha os atuais) ou com `contact <arquivos> --out ref.png --cols 4 --cell 150 --bg "#<fundo-do-app>"`. Vai anexada em toda geração e é a REF dos juízes.

### Passo 3 — Prompt
Parta do modelo em `references/modelos-de-prompt.md` (ou do prompt vencedor da receita, trocando só os itens). Essencial:
- Grade explícita ("<C> colunas x <L> linhas") e itens numerados na ordem de leitura.
- Fundo verde chroma #00FF00 liso (magenta #FF00FF se houver itens verdes); NUNCA branco quando precisa de transparência.
- Régua de detalhe com itens CONCRETOS da referência; por item, 1 objeto + 1–2 detalhes de identidade. Simplificar demais perde identidade; detalhar demais vira ruído em 64 px.
- Acabamento e contorno com hex; o que NÃO quer (texto, borda, sombra, brilhos soltos, pessoas, vazados).
- Fotos: 2×2 com calhas para explorar; final = 1 por geração (célula de folha tem só ~600 px).

### Passo 4 — Gerar
`node $S/scripts/chatgpt-image.mjs --prompt-file <p>.txt --ref <ref>.png --out <folha>.png [--timeout 420]` (padrão 300 s).
- Só 1 `--ref`; várias referências → junte antes com `contact a.png b.png --out ref_combo.png --cols 2 --cell 600`.
- `--continue` = ajuste na mesma conversa; `--chat <url>` = outra conversa existente.
- O script limpa o rascunho do compositor e confere o texto antes de enviar; aceita só imagem que não estava na tela antes. Às vezes o ChatGPT gera 2 variações (`_2`): recorte as duas e fique com a melhor.
- Erros: "chatgpt falhou 2x" (instável, ele já tentou de novo), "chatgpt recusou ou limitou" (leia `reply`), timeout; `screenshot` do erro fica ao lado do `--out`. Não repita igual mais de 1 vez (um resultado que não é o do prompt também conta como falha).

### Passo 5 — Recortar e tratar
`python3 $S/scripts/imgtool.py cut <folha> --out <dir> --grid LxC --names a,b,... --square --size 512 --pad 0.02 [--anchor bottom] [--norm area] [--fill-holes "#ffffff"]`
- `--grid` = LINHAS x COLUNAS (folha 4 col × 3 lin = `3x4`). Célula vazia pula o nome dela (warning) sem deslocar os outros.
- Já resolve: fundo e buracos de fundo fechados, alpha sem franja + despill, franja de 1 px colada ao contorno, pontinhos soltos do chroma, farelos de vizinhos, escala e centralização. Arte recortada antes disso: `clean <pngs> --out <dir> --bg <cor>` (só mexe em pixel com tom de fundo; confira por diff que o resto ficou idêntico). `--norm area` = peso visual igual; `--anchor bottom` = texto vai colado embaixo; `--fill-holes` = miolos fechados com cor (adesivo recortado pela silhueta).
- Confira que a imagem é a do SEU prompt: `bg` do JSON ≈ cor de fundo pedida e `count` = número de itens pedidos. Não bateu → gere de novo.
- Arte com detalhe da MESMA cor do fundo (ex.: rosa forte em fundo magenta): use `--holes keep`, senão áreas internas dessa cor viram furo.
- `issues`: `touches_edge` (item cortado pelo gerador → refazer esse item), `fringe`/`bg_left` (sobrou fundo → `--tol`/`--hole-tol` ou outra cor de fundo).
- Outros: `matte` (1 objeto), `cut --grid 2x2 --keep-bg` (fotos com calhas), `fit --size WxH --mode cover|contain` (proporção diferente da pedida NÃO é erro: o script ajusta).
- Cores de texto/realce: `palette <dir> --snap-file tokens.json` (`{"#tinta":"#contorno"}` tirados do código) UMA vez, no recorte original; guarde o resultado (`cores.json`). Recalcular após re-amostrar pode virar a cor em empate.

### Passo 6 — Prévia e crítica
Monte o resultado como o usuário vai ver: `app-render.mjs` com a cena da receita (ou `contact` sobre o fundo do app). Olhe 1 imagem e seja crítico: estilo, proporção, cores, fonte, peso visual, recorte. Antes de culpar o gerador, confira se o defeito não é da prévia (ex.: captura cortando a borda) ou algo que um script corrige (tamanho, escala, margem, cor de token).

- Prévia com coisa pequena (≤ 64 px) invertida/esbranquiçada e grande normal = modo escuro automático do navegador (ex.: flag `#enable-force-dark`) atuando numa página sem `color-scheme: only …`. É bug do app em produção também, não da arte: o app precisa declarar `<meta name="color-scheme" content="only dark|only light">` (confira se já declara).

### Passo 6b — Harmonia com o que já existe (obrigatório antes de integrar em app)
- Medida: renderize atuais e novos pelo código do app no mesmo tamanho (sobre fundo chroma) e compare área ocupada, altura e largura; os novos devem cair dentro da faixa dos atuais. Diferença que vem do próprio app (ex.: largura do texto) não é defeito da arte.
- Visual: atuais e novos ALTERNADOS nos tamanhos reais em que o app mostra (ex.: 64 px e 110 px) — 1 imagem.
- Varredura de resíduo: pixels com tom do fundo (ex.: G > max(R,B)+50 em fundo verde) por arquivo; o que sobrar deve ser cor legítima da arte.

### Passo 7 — Julgamento (opcional; quando o usuário pedir nota/aprovação)
`node $S/scripts/judge.mjs --ref ref.png --a <melhor_anterior>.png --b <nova>.png --labels V1,V2 --context-file <pasta>/contexto.txt --out <pasta> [--threshold 80]`
- Juiz único: codex (decisão do usuário, 2026-12-02: dois juízes gastam demais). Medido nesta sessão com as mesmas imagens: codex variou ±2–3; agy ±5, com críticas contraditórias entre rodadas. `--judges agy` ou `codex,agy` só se o usuário pedir.
- Ruído: diferença ≤ 3 pontos entre A e B é EMPATE (o JSON traz `empate`) — até o vencedor pode inverter entre execuções. Empate: não gaste rodada; mostre as duas ao usuário e ele decide (V7 × V8 dos stickers foi assim).
- Escreva o contexto UMA vez em `contexto.txt` e use o mesmo arquivo em todas as rodadas: mudar o texto muda a nota.
- SEMPRE comparativo (REF + melhor anterior + nova): nota isolada engana e não mostra regressão.
- Aceite: nota do codex ≥ 80 (padrão; o usuário pode pedir outro corte). Ao atingir, mais 2 rodadas de confirmação. O codex é generoso (deu 82–86 à versão final dos stickers): leia as críticas, não só a nota.
- Leia o arquivo completo do juiz só nas seções que vai usar (REGRESSOES, ITENS_FRACOS, MELHORIAS).

### Passo 8 — Refinar sem regredir (opcional)
- Ajuste global de estilo (acabamento, contorno, nível de detalhe) → folha inteira nova.
- Poucos itens fracos → folha menor só com eles (modelo "Refazer só alguns itens") e junte com `norm`.
- Melhor versão ITEM A ITEM entre rodadas já recortadas e normalizadas → COPIE os arquivos (não passe por `norm` de novo: re-amostra e muda pixel e cor). Confirme por hash.
- Compare sempre com a anterior: melhorar 5% num detalhe não pode piorar o todo.

## Entrega
Ao integrar arte num app, use UM tipo de desenho para tudo (ex.: todos imagem): misturar SVG desenhado, emoji, imagem e "só texto" faz uma mudança de CSS quebrar só uma parte (já aconteceu). Converta o legado (renderize o desenho atual com `app-render --transparent`) e ponha um teste que barre outro tipo.

Integrar e publicar: siga a receita do projeto (formato de arquivo do ambiente, onde a arte mora — no build do app ou num storage —, como publicar e conferir). Nunca suponha o caminho até produção: leia os scripts de deploy e a doc do projeto.

Uma página/folha de revisão (caminho absoluto) + pasta `final/` (artes, `cores.json`, prompt). Integrar no projeto (copiar assets, mexer em código) só com pedido. Ao terminar num projeto novo ou com aprendizado novo, crie/atualize `references/projetos/<projeto>/README.md` (receita, prompt vencedor, notas, o que falhou).
