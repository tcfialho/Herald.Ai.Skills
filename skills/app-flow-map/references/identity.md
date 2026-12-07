# Capturar a identidade da aplicação

O mapa tem uma gramática fixa (metrô, estações, pílulas, tour). O que muda de aplicação para aplicação é a **pele**.
Objetivo: quem conhece o produto bate o olho no pôster e reconhece o app antes de ler o nome.

## Onde procurar os tokens (nesta ordem)
1. Variáveis CSS em `:root` / tema (`--bg`, `--primary`…), `tailwind.config`, `theme.ts`, tokens de design system.
2. Constantes de cor no JS (paletas, "trio" de cores que se alternam, cor de status).
3. `@font-face`, `<link>` de fontes, `font-family` dos títulos e do corpo.
4. Logo (SVG no HTML/assets): forma, gradiente, ângulos.
5. Se não houver tokens, rode a aplicação e leia `getComputedStyle` dos elementos principais (fundo, botão primário, título).

## Mapeando tokens no theme.css
| Variável | De onde vem |
|---|---|
| `--bg` | Fundo da aplicação. Se ela for clara, use uma versão bem escura da cor de marca (o mapa é noturno para as telas brilharem) — ou faça o mapa claro se a marca for essencialmente clara. |
| `--display` | A fonte mais expressiva da marca (logo, títulos, fonte decorativa). |
| `--ui` | A fonte de texto da aplicação. |
| `--title-gradient` | Gradiente/cor do logo. |
| `--motif-bg` | Padrão de fundo com o motivo (SVG em data-URI com baixa opacidade). |
| cores das `LINES` | 3–6 cores da paleta real; se faltar cor, derive (mais clara/escura) da paleta, nunca invente fora dela. |
| `APP.marker` | Forma dos marcadores: a forma do logo/ícone (hexágono, quadrado, losango) ou círculo. |

Sirva as fontes pela própria aplicação (mesma origem): o mapa fica offline e idêntico ao app.

## Dose: elegante, não carnaval
O mapa **traz elementos** da aplicação; ele **não vira a aplicação**. Pense em maquiagem que realça, não que esconde.
- **Um** motivo principal, aplicado em poucos lugares-chave (marcadores, capa, fundo bem sutil). Se o motivo
  aparece em tudo, ele some e vira ruído.
- **Padrão de fundo quase imperceptível** (opacidade ~5%). Se ele compete com títulos ou números de seção, está forte demais —
  confira os números grandes de seção (o "02" atrás do título) no print: têm que continuar legíveis.
- **Brilho com parcimônia.** As telas já brilham sozinhas (são a aplicação). Halo dos botões = anel fino que respira,
  sem brilho espalhado (vira caixa leitosa).
- **Nada de auroras, névoas ou manchas de cor desfocadas** atrás das seções: parecem nuvem suja e foram rejeitadas.
  A cor de cada jornada já está na linha, no título e nos marcadores — é o bastante.
- **Linguagem simples, nada de jargão de metrô**: "tela", "tela em várias jornadas", "jornada", "leva a outra tela",
  "abre por cima". O metrô é só a metáfora visual.
- Teste final: "tirei algo e ficou pior?" Se não, tire.

## Escolhendo o motivo-assinatura
Pergunte: "o que um usuário frequente reconheceria num recorte de 2 cm?". Candidatos:
- **Forma** do logo/ícone repetida no produto (hexágono de colmeia, círculo de stories, cantos de cartão).
- **Padrão** de fundo característico (grade, grão, ondas, pontos).
- **Tipografia** marcante (script, serifada, mono).
- **Luz/efeito** (neon com glow, glassmorphism, sombra dura brutalista).

Escolha **um** principal e no máximo um de apoio. Aplique em: marcadores das estações, fundo do canvas,
nome gigante da capa e brilho das telas. Não recolora as telas — elas são a aplicação ao vivo.

## Exemplo: app social com grade de fotos em colmeia
- Tokens: fundo `#14091e`; trio que se alterna nos hexágonos `#ff9a3c` / `#ff4fa3` / `#c05cff`; verde de online `#3ddc84`;
  rosa pálido `#f8deec`; logo em gradiente `#fa326b → #ff925e`; Inter no texto; Kaushan Script nos stickers.
- Motivo-assinatura: **hexágono** — marcadores hexagonais, logo hexagonal ao lado do nome na capa, grade de colmeia
  do próprio app no fundo a ~6% de opacidade (a 18% ela apagou os números de seção), nome do app na fonte dos stickers
  com o gradiente do logo. Brilho só o que o app já tem.
- Linhas: Onboarding rosa, Descoberta roxo, Conexões laranja, Stickers verde, Meu perfil rosa-pálido.
