# Receita V3 aprovada — Big Forest

Em 2026-10-09 o usuário escolheu `big-forest-sky-plane-ai-v3.png`. Este registro descreve o processo observado; geração por IA não promete repetibilidade idêntica.

## Foco e decisões

O fundo é uma faixa panorâmica, não uma cena nova. Preservar azul saturado, branco luminoso, sombras azul/pervinca, grupos de nuvens e hierarquia visual. Modernizar o desenho interno com volumes limpos, sem paisagens adicionais.

Gerar só a camada opaca de céu permitiu fixar os cortes depois. As tentativas de textura completa com transparência tinham manchas e limites deslocados; a causa interna exata dos artefatos não foi demonstrada. Simples upscaling/blur foi rejeitado pelo usuário.

## Geometria medida

Original RGBA: 1024 × 256. SHA256: `19435bbffc8d19d147d914e650e0bcf2fd497bd55472fd8471f024b80e2ef878`.

| Região | Linhas originais, inclusivas | Linhas finais, inclusivas |
|---|---|---|
| Céu/nuvens | 0–87 | 0–351 |
| Transição verde | 88–127 | 352–511 |
| Verde uniforme | 128–223 | 512–895 |
| Transparência | 224–255 | 896–1023 |

Azul de fundo RGB(0,72,255), `#0048FF`; primeira linha verde RGB(182,255,182); verde uniforme RGB(0,109,0), `#006D00`. Alpha255 antes da linha896, alpha0 depois. Coordenadas começam em zero.

Massa dominante aproximadamente x8%–49%; pico próximo de x19%, cortado pelo topo. Grupo central x53%–71%; direito x76%–99%. Preservar nuvens altas, intervalos e vazios azuis. Percentuais são guias; o original é a referência espacial principal.

## Preparação e prompt

1. Recortar `(0,0,1024,88)` e converter para RGB opaco.
2. Esticar para 2048 × 704 com nearest-neighbor. O guia tem nuvens deliberadamente altas; o prompt manda preservar essa geometria, não corrigir proporções.
3. Inspecionar o guia e passá-lo como referência ao `image_gen` integrado, com `transparent_background=false` e texto integral de `v3-prompt.txt`.
4. A V3 pediu ilustração digital refinada, estruturas internas ligeiramente simplificadas, volumes limpos, branco forte, sombras violetas/azuis leves e névoa ciano/branca só nos 4% inferiores.

O modelo de imagem não foi identificado no resultado da ferramenta; registrar apenas `image_gen` integrado. O prompt exato está preservado sem depender do histórico ou de `.temp/`.

## Composição efetivamente usada

- Ajustar a camada nova para 4096 × 352 via Lanczos4. Isso adapta arte nova à geometria, não amplia nuvens do original.
- Obter máscara de áreas originalmente uniformes de azul, erodida por kernel7 × 7; calcular cor mediana nas áreas claras correspondentes da geração e ajustar suavemente para `#0048FF`.
- Nas linhas320–351, misturar arte com cores médias das linhas originais80–87 usando peso `((y-320)/31)^1.5`, para recompor o recorte de névoa.
- Obter médias RGB por linha88–127 e interpolar para160 linhas. Fixar primeiras4 linhas em RGB(182,255,182), últimas4 em RGB(0,109,0). Não inventar vegetação.
- Preencher512–895 com RGB(0,109,0), alpha255;896–1023 com RGBA(0,0,0,0).
- Salvar PNG separado. Original e runtime não foram alterados.

O original fornece a geometria de áreas claras, cores da névoa/verde e limites. A camada de nuvens é nova arte de IA, sem colagem dos pixels das nuvens originais.

## Artefatos preservados

- `../assets/big-forest-original.png`: referência espacial/paleta.
- `../assets/big-forest-approved-ai-v3.png`: acabamento aprovado.
- `../assets/big-forest-ai-v3-raw.png`: arte de IA antes da composição.

## Evidência e limites

Dimensões, cortes e alpha foram verificados; três composições foram inspecionadas visualmente. Na V3, interseção/união das máscaras de regiões claras foi0.9449 após redução do céu para1024 × 88 e limiar R>90 e G>90. Isso mede regiões claras, não similaridade artística ou silhuetas exatas.

A V3 foi aprovada pelo usuário. As imagens do agy foram inspecionadas, mas mudaram demais a distribuição; o agy não produziu a V3 aprovada e não é dependência desta skill.

Na criação desta skill, o helper foi executado usando as cópias preservadas do original e da camada crua. O guia preparado e a composição final foram idênticos pixel por pixel aos artefatos da receita aprovada. Isso valida a reprodução da preparação/composição; não torna a geração futura de IA determinística.

Não foi comprovado uso da V3 no jogo. O consumidor usa canvas de altura224, nearest filtering e scroll nas unidades da faixa original; trocar só o PNG por uma textura4× não comprova integração correta. Integração futura exige pedido próprio e validação da escala, scroll e aparência no jogo.

Para outros fundos do vr32xfan, reutilizar a separação de arte e geometria. Medir limites, cores, elementos e alpha daquela referência antes de adaptar prompt/helper. Não copiar a geometria ou as nuvens de Big Forest para um cenário diferente.
