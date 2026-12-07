---
name: vr32xfan-backgrounds
description: Refazer com IA qualquer imagem de fundo do jogo vr32xfan, analisando os elementos, cores, camadas e cortes próprios de cada referência. Preservar composição e posições enquanto moderniza a arte, usando a V3 de Big Forest como exemplo de técnica aprovada.
---

# Fundos do vr32xfan

Produzir arte realmente redesenhada por IA, com estilo arcade e geometria registrada. A referência de qualidade é `assets/big-forest-approved-ai-v3.png`, escolhida pelo usuário em 2026-10-09. Ampliação, interpolação ou blur do original não satisfazem este pedido.

## Analisar cada fundo antes de escolher a receita

A skill atende fundos deste jogo com quaisquer elementos: céu, mar, montanhas, cidade, floresta, terreno ou outras composições. Não pressupor nuvens, faixa verde, horizonte único, transparência inferior ou divisão em três camadas.

Para cada imagem, identificar o conteúdo real, dimensões, áreas de cor, transições, silhuetas importantes, sobreposições, recortes/alpha e eventual repetição horizontal. Identificar no código como a imagem é exibida. Medir as coordenadas daquela referência e registrar as invariantes que a geração deve preservar.

Se o fundo precisar de cortes rígidos, fixar os limites medidos na composição. Se tiver horizonte irregular, montanha, costa ou sobreposição orgânica, preservar seu contorno com máscara registrada, sem forçar linhas horizontais. Gerar apenas as camadas necessárias; não impor o número de camadas da experiência anterior.

Construir o prompt descrevendo os elementos observados e a transformação pedida. Reaproveitar da V3 o foco em arte nova, registro espacial e composição controlada; não copiar automaticamente nuvens, azul, verde, percentuais, cortes ou névoa. O acabamento aprovado orienta a qualidade, não obriga outro cenário a parecer Big Forest.

## Referências e escopo

- Checkout desta receita: a pasta `vr32xfan` do projeto (confirme onde está nesta máquina).
- Original Big Forest: `public\assets\big-forest-sky-plane.png`; consumidor: `src\retail_2d_scenery.js`.
- Leia [references/v3-recipe.md](references/v3-recipe.md) antes de gerar: decisões, coordenadas, resultados e limites.
- Prompt exato da geração vencedora: [references/v3-prompt.txt](references/v3-prompt.txt).
- Cópias do original, camada crua de IA e V3 final estão em `assets/`.
- Use o `image_gen` integrado e as instruções da skill `imagegen` disponível. Não invente modelo/API nem substitua silenciosamente por outro provedor.
- Criar variantes não autoriza substituir o original, integrar ao runtime ou fazer commit. Só delegue ao agy quando fizer parte do pedido.

## Fluxo

1. Identificar e inspecionar o fundo real e seu consumidor. Medir tamanho, cores, cortes, alpha e contornos dos elementos relevantes. Preservar o original.
2. Separar geração artística de composição geométrica. Para Big Forest, gerar só o céu opaco e aplicar verde/alpha depois. Em outro fundo, medir suas próprias camadas.
3. Preparar um guia espacial da camada escolhida, preservando seu registro. Só para a receita Big Forest, usar `scripts/background_layers.py prepare --recipe big-forest-v3`: recortar linhas0–87 e esticar para2048 × 704 por nearest-neighbor. Para outro cenário, escolher recortes e dimensões próprios. Esticamento, quando útil, é temporário e deve ser invertido na composição.
4. Inspecionar o guia com `view_image` e usá-lo como referência/edit target no `image_gen`. Pedir pintura nova e detalhe interno, preservando silhuetas, espaços e posições da referência. Se houver esticamento técnico, mandar manter essa geometria na geração para desfazê-lo depois.
5. Escrever o prompt específico da imagem. No exemplo Big Forest, usar branco forte, sombras azul/pervinca claras, azul saturado, névoa só nos4% inferiores do céu e nenhum objeto extra/margem acima do pico esquerdo. Em outro fundo, preservar sua paleta e seus elementos. Gerar camadas opacas quando não houver motivo para alpha; aplicar transparência conforme a referência real.
6. Compor usando as coordenadas/máscaras medidas. Só para Big Forest, `scripts/background_layers.py compose --recipe big-forest-v3` encaixa o céu, calibra azul, recompõe névoa/gradiente, fixa verde e alpha. Para outra estrutura, adaptar a composição ao fundo observado; não executar esse helper com defaults de Big Forest por conveniência.
7. Validar dimensões, alpha, cortes e máscaras da imagem salva; no exemplo Big Forest, usar `verify --recipe big-forest-v3`. Inspecionar o final lado a lado com sua referência e consultar V3 como padrão de acabamento. Conferir elementos, faixas, tons, manchas, recortes e continuidade lateral. Máscara numérica é auxiliar, não substitui inspeção visual.
8. Salvar variantes finais no workspace com nomes novos e informar diferenças reais. Aprovação visual não comprova integração no runtime.

## Helper

Dependências locais verificadas: Python, Pillow, NumPy e OpenCV. O helper não instala dependências nem gera arte com IA.

Rode na raiz do checkout `vr32xfan`.

```powershell
python "$HOME\.codex\skills\vr32xfan-backgrounds\scripts\background_layers.py" prepare --recipe big-forest-v3 --original "public\assets\big-forest-sky-plane.png" --output ".temp\sky-guide.png"

python "$HOME\.codex\skills\vr32xfan-backgrounds\scripts\background_layers.py" compose --recipe big-forest-v3 --original "public\assets\big-forest-sky-plane.png" --generated "CAMINHO_ABSOLUTO_DA_CAMADA_GERADA_POR_IA.png" --output "public\assets\big-forest-sky-plane-ai-v4.png"
```

O helper exige `--recipe big-forest-v3` para não aplicar automaticamente esses valores a outra imagem. Seus defaults são escala4, verde88, verde uniforme128, alpha224 e névoa80 nas coordenadas originais. Parâmetros permitem ajustar essa mesma estrutura de camadas, mas não tornam o helper apropriado a mar/cidade/montanhas ou outras estruturas. O helper recusa sobrescrita.

A calibração de áreas claras e a métrica de máscara foram feitas para céus azuis com nuvens claras. Fundos noturnos, avermelhados ou com outras camadas exigem adaptar essa parte; mudar apenas `--sky-color` não garante suporte a outra família de paleta.

## Critérios da receita aprovada

- Arte nova de IA nas nuvens; não colar pixels das nuvens originais no resultado.
- Mesmos grupos e espaços aproximados, com pico principal tocando o topo. Registro espacial tem prioridade sobre novidade.
- Cortes exatos por composição, não por instruções numéricas ao gerador.
- Alpha apenas na faixa inferior; nenhum preto opaco ou buraco no céu/verde.
- Original intacto; sem alterações de gameplay.

A preferência pela V3 comprova aprovação desta receita, não qualidade automática de toda geração futura. Se a arte divergir, corrigir o detalhe observado no prompt e reinspecionar. Nunca substituir uma falha por upscaling e chamá-lo de reconstrução por IA.
