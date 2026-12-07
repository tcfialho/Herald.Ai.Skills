---
name: pages-publish
description: Publica uma pasta estática na Cloudflare Pages (wrangler) e confere por hash que o site em produção serve exatamente os arquivos enviados, num único comando com saída JSON curta. Use para publicar/atualizar qualquer site ou PWA hospedado na Cloudflare Pages, ou só conferir se o que está no ar bate com a pasta local.
---

# pages-publish

Um script publica e confere. Não abra o navegador nem busque páginas à mão: confie no JSON.

Tudo nesta skill deve ser feito visando a máxima economia de tokens e de contexto: leia e traga para o contexto só o estritamente necessário.

## Pré-requisitos
- `CLOUDFLARE_API_TOKEN` no ambiente (nunca como argumento). Cada projeto documenta onde está o token e o ID da conta (procure no projeto, ex.: `credenciais/README.md`).
- A pasta já montada pelo build do projeto (ou passe `--build "<comando>"`).

## Faltou token, conta ou nome do projeto? Pesquise, não pare
Faltar dado no ambiente ou no repo não é motivo para dizer "não consigo". Tente achá-lo antes de perguntar ao usuário.
1. Docs do projeto atual e de projetos vizinhos (README, HANDOFF, AGENT, `credenciais/`, `.env*`, `wrangler.*`, scripts de deploy).
2. Histórico de sessões (`~/.claude/projects/*`, `~/.codex/sessions`): busque só o trecho necessário, sem trazer o arquivo inteiro.
3. Só pergunte ao usuário se nenhuma fonte tiver o dado, dizendo onde já procurou.
Nunca imprima o token: passe por variável de ambiente e não deixe aparecer na saída.

## Comando
```
CLOUDFLARE_API_TOKEN=... node ~/.claude/skills/pages-publish/scripts/pages-publish.mjs \
  --project <projeto-pages> --dir <pasta> [--account <idConta>] [--url https://dominio-proprio] \
  [--build "<comando>"] [--files caminho1,caminho2] [--branch main] [--verify-only]
```
- `--url`: padrão `https://<projeto>.pages.dev`; use o domínio próprio se houver.
- Confere `index.html`, os arquivos de `--files` e os 3 maiores .js/.css (a Pages serve `pagina.html` em `/pagina`).
- `--verify-only`: não publica, só compara pasta local x site no ar.

## Resultado
- Código 0: publicado e todos os arquivos `ok`. Relate `deployment` e `url`.
- Código 1: `error` (token, build, wrangler) ou algum arquivo `diferente` depois de ~40 s de tentativas. Relate o que veio no JSON; não repita sem mudar algo.

## Projetos com montagem própria
Se o projeto tem script que monta e publica (ex.: `node tools/publish-site.mjs`, que monta `.temp/site`), rode-o e depois confira com `--verify-only --dir .temp/site --project <projeto>`. Ou monte a pasta e publique por esta skill.

## Regras
- Publicar é ação externa: só com pedido do usuário.
- `wrangler@4` fixo (nunca `latest`); roda numa pasta temporária para não ler configs locais.
