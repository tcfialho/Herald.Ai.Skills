# Modelos de prompt

Troque o que está entre <>. Mantenha as regras de composição: são o que faz o recorte por script funcionar.

## Folha de itens pequenos (ícones, stickers, emojis, badges, objetos)
```
Gere UMA imagem quadrada: folha com <N> <ÍCONES-ILUSTRAÇÃO> numa grade <C> colunas x <L> linhas, no MESMO estilo da imagem anexa (referência: copie traço, paleta, nível de detalhe e acabamento; não copie os temas). Régua de detalhe: <2 itens concretos da referência>.
SOMENTE <a ilustração> — SEM <texto, contorno branco de adesivo, sombra, brilhos soltos> (<o app desenha isso>).
Estilo: <contorno: cor hex e espessura>, <acabamento: flat/gradiente de 2 tons/1 reflexo pequeno>, <paleta em hex>. Silhueta compacta legível a 64 px; todos com o mesmo peso visual; sem pessoas/rostos; sem vazados grandes; base larga (se vai texto embaixo).
Itens (linha por linha, esquerda->direita) com o detalhe de identidade obrigatório:
1) <objeto> (<cor dominante>): <1–2 detalhes que dão identidade>;
...
Composição: cada item centralizado na sua célula ocupando ~75% dela, nada se toca nem encosta na borda; fundo 100% liso verde chroma puro #00FF00 (use magenta #FF00FF se houver itens verdes), sem gradiente, sem textura, sem linhas de grade; não use a cor do fundo dentro dos itens.
```
Grade por quantidade: 1–4 → 2×2; 5–6 → 3×2; 7–9 → 3×3; 10–12 → 4×3; 13–16 → 4×4.
Recorte: `cut --grid <L>x<C> --names ... --square --size <px> --pad 0.02 [--anchor bottom] [--norm area]`.

## Refazer só alguns itens (sem regredir o resto)
```
Gere UMA imagem quadrada: folha com <N> itens numa grade <C>x<L>. A imagem anexa tem, à esquerda, a referência de estilo do app e, à direita, a nossa folha anterior: mantenha EXATAMENTE o traço, o contorno e o acabamento da folha anterior. Estou refazendo só estes itens, com estes ajustes: <item: ajuste>; ...
<mesmas regras de composição e fundo>
```
Junte a referência e a folha anterior numa única `--ref`: `python3 $S/scripts/imgtool.py contact ref.png folha_anterior.png --out ref_combo.png --cols 2 --cell 600 --bg "#<fundo>"`. Itens refeitos + mantidos: `python3 $S/scripts/imgtool.py norm <dir_mantidos> <dir_refeitos> --out <dir> --square [--anchor bottom]` (use o mesmo `--anchor` do recorte).

## Foto (perfil, retrato, cena fotorrealista)
```
Gere UMA foto <fotorrealista> vertical <proporção, ex. 5:6>: <quem — pessoa fictícia adulta, idade, estilo>, <cena/lugar>, <enquadramento: selfie/busto, rosto ~40% do quadro>, <luz>. Aparência de foto real de celular, sem texto, sem logos, sem marca d'água.
```
Variações: "4 fotos diferentes numa grade 2x2 separadas por calhas brancas retas iguais com margem branca" → `cut --grid 2x2 --keep-bg`. Final: 1 por geração → `fit --size <WxH> --mode cover`.

## Ilustração única (capa, fundo, banner, cena)
```
Gere UMA imagem <proporção> de <cena>, estilo <referência/descrição concreta>, paleta <hex>. <O que deve ficar livre para texto/UI e onde>. Sem texto, sem logos.
```
Tamanho final: `fit --size <WxH> --mode cover|contain`.
