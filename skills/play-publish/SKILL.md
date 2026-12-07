---
name: play-publish
description: "Publica um app Android (AAB) no Google Play, com um único comando que devolve JSON curto. Usa a API oficial do Google Play quando há chave de conta de serviço (rápido, sem navegador) e o Play Console pelo navegador logado (CDP) quando não há. Use sempre que for subir versão na Play Store / teste interno / pré-lançamento, conferir a versão publicada numa faixa ou publicar um rascunho. Genérica: serve para qualquer app da conta."
---

# play-publish

Um script faz o fluxo inteiro e responde uma linha JSON. O campo `via` diz o caminho usado: `api` ou `browser`. Não tire screenshots nem leia a página: confie no JSON. Só abra o `screenshot` que o JSON indicar quando ele trouxer `error`.

## Os dois caminhos
| Caminho | Quando | Como funciona |
|---|---|---|
| **API** (preferido) | Há chave (`--key` ou `PLAY_SA_KEY`) **e** `--package` | Google Play Developer API: abre um edit, envia o AAB, põe na faixa e confirma. Cerca de 30 s, sem navegador. |
| **Navegador** (reserva) | Sem chave, ou a API recusou a chave (sem permissão, chave revogada), ou `--resume`/`--track-url` | Play Console pelo navegador logado (CDP). Salva rascunho, revisa avisos e publica. |

Se a API falhar por outro motivo (AAB recusado, versão repetida), o script para e relata: não tenta o navegador, porque o problema é do pacote, não do acesso.

## Faixas
| Faixa | `--track` | API | Situação |
|---|---|---|---|
| Teste interno | `internal-testing` (padrão) | `internal` | Validado ao vivo pelos dois caminhos. |
| Teste fechado | `closed-testing` ou `--track-url <url>` | `alpha` | A faixa fechada padrão vai pela API; outra faixa fechada (URL própria) só pelo navegador. Não validado ao vivo. |
| Teste aberto | `open-testing` | `beta` | Exige acesso de produção; o navegador detecta o bloqueio e para (código 2); a API devolve o erro do Google. |
| Produção | `production` | `production` | Igual ao teste aberto. Exige revisão do Google; confirme a primeira vez olhando o JSON. |

Conta pessoal só ganha acesso de produção depois de um teste fechado (regra da Play). Até lá, só o teste interno publica.

## Pré-requisitos
1. **Para a API:** chave JSON de uma conta de serviço do Google Cloud, com a "Google Play Android Developer API" ativada no projeto e a conta convidada no Play Console (Usuários e permissões) com permissão de lançar versões no app. Cada projeto documenta onde está a chave (procure no projeto, ex.: `credenciais/README.md`).
2. **Para o navegador:** Chromium/Chrome aberto com `--remote-debugging-port=9222` e logado no Play Console (nunca `--headless`, nunca fechar o navegador). O script acha o navegador pela porta 9222 (`CDP_PORT` troca a porta; se a porta pedida não responder, ele para com erro em vez de usar outro navegador); `CDP_WS` força um endereço exato.
3. IDs da conta e do app do Console (ficam na URL `/developers/<dev>/app/<app>/`) e o nome do pacote Android. Guarde-os na documentação do projeto.
4. AAB assinado gerado pelo build do próprio projeto, com **versionCode maior** que o publicado (veja `before` no `--status`).

## Passos
1. Estado atual:
   `node ~/.claude/skills/play-publish/scripts/play-publish.mjs --dev <dev> --app <app> --key <chave.json> --package <pacote> --status`
   devolve `before` (ex.: `20 (1.0.19)`) e `status`. Sem `--key`, lê pelo navegador.
2. Suba o versionCode/versionName no projeto, gere o AAB, faça o commit.
3. Publique: `... --aab <arquivo.aab> --publish` (mesmos `--dev --app --key --package`). Sem `--publish`: pela API, envia e valida tudo e descarta o edit; pelo navegador, envia, salva o rascunho, revisa e para.
4. Leia o JSON:
   - `published: true` e `after` com a versão enviada = pronto. Relate `via`, `after` e `status`.
   - `apiFallback` presente: a API recusou a chave e o navegador assumiu. Relate o motivo; a chave pode ter sido revogada ou perdido a permissão.
   - código 2 com `stopped` (navegador): aviso não previsto em `messages`. Mostre ao usuário; se for aceitável, rode `--resume --publish --allow-warning "<regex>"` (publica o rascunho já salvo, sem reenviar).
   - código 2 com `error`: versão repetida, erros na versão ou faixa bloqueada. Não insista; relate.
   - código 1: falha de rede, de tela ou de upload; leia `error`. "a aba do navegador caiu" = o Chromium derrubou a aba do Console: recarregue a página ou reinicie o navegador (o usuário decide) e rode de novo.

## Regras
- Publicar é ação externa: só com pedido explícito do usuário.
- Navegador: o script sempre salva o rascunho antes de avançar. Aviso aceito por padrão: falta do arquivo de desofuscação (apps sem R8). Qualquer outro aviso para antes de publicar.
- API: não há tela de avisos; o Google recusa no envio o que for erro. Para apps com R8, o AAB já leva o mapa de desofuscação.
- A chave publica o app: guarde-a onde o projeto guarda segredos e nunca a passe para serviços externos.
- Textos do Console reconhecidos em português (validado) e inglês (não validado ao vivo).
