# Prompts

## Imagem-alvo
Em inglês, usado literalmente. `base.txt` é comum a todas as cenas; o extra muda por cena.

**Base** (modelo)
> Edit IMAGE 1, a real screenshot of <gênero e estilo do jogo>. Keep the exact same camera, layout, objects, characters, positions and colors. Remove all text and HUD overlays; reconstruct what is behind them. Goal: the same game remade today, stunning, same soul. <IDENTIDADE em maiúsculas, com o que é e o que nunca virar>. <LUZ: direção, sombras de contato, faces quentes contra frias>. <CADA MATERIAL: o que ganha, e "not X" para o erro provável>. Rich contrast and color, no haze over the foreground, no washed-out look. No photorealism, no extra objects, no text.

Jogo realista: tire "No photorealism". Pixel art: "keep the exact pixel grid and palette family, no smoothing". 2D: troque luz por volume, camadas e profundidade.

**Base aprovada pelo dono** (corrida poligonal, 22/12/2026)
> Edit IMAGE 1, a real screenshot of a polygonal arcade racing game. Keep the exact same camera, horizon tilt, track layout, cars (position, shape, livery), buildings, hills, water and people. Remove all text and HUD overlays; reconstruct what is behind them. Goal: the same game remade in 2027, stunning, same soul. World geometry stays crisp low-poly with flat facets. SKY AND CLOUDS MUST BE SMOOTH, soft, volumetric cumulus with bright sunlit tops and gently shaded bases, deep saturated blue sky; NEVER facet the clouds. Strong low sun: long, crisp contact shadows on the asphalt, warm lit faces against cool blue-violet shaded faces, bounce light. Asphalt with fine grain, rubber marks and subtle sheen. Grass in many saturated greens, not yellow or olive. Rich contrast and color, no haze over the foreground, no washed-out look. No photorealism, no extra objects, no text.

**Extras que funcionaram**
- Clima: "OVERRIDE of the weather: heavy rainstorm. Dark dramatic smooth storm clouds, wet asphalt with sharp reflections of <objetos>, tire spray, rain streaks, distant lightning. Keep the same camera and objects."
- Hora: "OVERRIDE of the time of day: sunset. Sun near the horizon, orange and magenta smooth clouds, very long shadows, <relevo> glowing red on lit facets and violet in shade. Keep the same camera and objects."
- Cena: nomeie o que há nela e o que a luz faz ali ("red steel bridge casting long crisp cable and beam shadows across the road").
- Defeito da captura: peça para tirar ("remove the hexagon blobs near the car").

**O que deu errado**
- Costa61, recusado pelo dono: pedir "rock texture, cracks, strata" num jogo de faceta chapada fugiu do conceito gráfico. Use "one flat solid color per facet, improve only the lighting, no rock texture".
- Mar com uma linha só no prompt saiu sem capricho: cada elemento grande da cena merece um parágrafo próprio (cor por profundidade, onda, espuma, brilho, reflexo).
- Prompt reescrito pelo agente: nuvens suaves viraram polígonos.
- Pedir só "melhor visual", sem nomear luz e materiais: mudança tímida.
- HUD na captura: o gerador gasta esforço redesenhando texto.
- Placas e arquibancadas mudam de detalhe: entram na lista IGNORAR.

## Elementos (separar a imagem)
> Só leitura: não edite nem delegue. Abra ATUAL (<caminho>) e ALVO (<caminho>), mesma cena. Olhe o ALVO com calma, de cima a baixo e do fundo para a frente, e separe TUDO que compõe a imagem em elementos (ex.: céu, cada tipo de nuvem, sol e raios, relevo distante, vegetação, construções, chão, marcas no chão, água, personagem ou veículo, sombras, partículas, atmosfera). Nada de fora: a soma dos elementos cobre a imagem inteira. De 8 a 15 elementos: agrupe os que usam a mesma técnica, separe os que usam técnicas diferentes (nuvem cheia e nuvem fina são dois).
>
> Para cada elemento: nome; caixa [x,y,largura,altura] em frações de 0 a 1 em volta do melhor exemplo dele no ALVO; o que o faz convencer no ALVO, em 3 a 5 traços visíveis (forma, borda, volume, luz, cor, textura, variação, escala); quais desses traços faltam no ATUAL; se o ATUAL já é melhor em algo; distância até o ALVO de 0 (igual) a 5; peso na impressão geral de 0 a 5; termos de busca técnicos em inglês para reproduzi-lo em tempo real.
>
> Responda só JSON: {"elementos":[{"nome":"","caixa":[0,0,0,0],"tracos_alvo":[],"faltam_no_atual":[],"atual_melhor_em":"","distancia":0,"peso":0,"busca":[]}]}

## Pesquisa de técnicas (subagente com web)
> Só pesquisa: não edite código nem delegue. Abra as imagens ATUAL (<caminho>) e ALVO (<caminho>), mesma cena. Motor: <motor, versão, API gráfica>. Hardware e orçamento: <GPU, fps, ms livres>. O jogo já tem: <efeitos existentes>. Elemento: <nome>, recortes <NN-atual.png> e <NN-alvo.png>, traços que faltam: <lista>, busca inicial: <termos>. Ignore no ALVO: <lista>. Já falhou: <lista>.
>
> Abra os recortes e trate só deste elemento. Busque na web como jogos e demos reais conseguem o realismo dele e traga 2 ou 3 técnicas DIFERENTES, incluindo uma barata (pré-calculada, textura, truque de arte). Prefira código que rode neste motor; depois palestra ou artigo técnico; blog genérico não serve. Abra cada fonte antes de citar; a que não abriu fica fora da lista. Antes de técnica nova, diga o que já sai de graça mudando valor (ângulo do sol, cor da luz, exposição).
>
> Por técnica: nome; que parte do ALVO ela reproduz e qual não; link do código ou artigo; licença; compatível com a versão do motor (sim, não, adaptar o quê); custo publicado, com o hardware da medição, ou "sem dado"; defeito típico na imagem; esforço (baixo, médio, alto).
>
> Feche com: a combinação recomendada, na ordem de implementar; o protótipo mínimo que prova ou reprova a primeira; o que do ALVO não cabe no orçamento. Separe o que leu na fonte do que é inferência. Até 700 palavras.

## POC barata (subagente que pesquisa e prova)
> Você pesquisa e prova. Técnicas candidatas: <tecnicas.md>. Imagens: ATUAL (<caminho>), ALVO (<caminho>). Trabalhe SÓ em <pasta poc>; não toque no jogo, não publique, não instale nada global, não delegue.
>
> Monte UMA cena mínima que imite a do ALVO com formas simples (mesma câmera, direção do sol, materiais e cores), no mesmo motor e versão do jogo: <motor, versão, onde está a biblioteca local>. A opção base precisa imitar o ATUAL, com os defeitos dele: confira cor e brilho em 3 pontos contra a captura antes de testar técnica, senão o ganho sai falso. Elemento que NÃO está em teste nunca vira imitação pior: use a própria captura do jogo como fundo ou deixe cinza liso com o rótulo "fora do teste". Ponha as 2 ou 3 candidatas mais promissoras como opções ligáveis por parâmetro (?t=base, ?t=a, ?t=b, ?t=ab), com o resto idêntico. Código descartável, o mínimo para a técnica aparecer.
>
> Teto: <minutos> min ou <tentativas> correções por técnica. Estourou: marque REPROVADA NO TETO e siga.
>
> Para cada opção: foto na resolução real, sem erro no console, e custo por quadro com a GPU sincronizada (aqueça, alterne as opções, mediana e p95; diga o hardware). Abra cada foto e compare com o ALVO. Para a escolhida, mova a câmera em 8 quadros seguidos e procure tremor, cintilação e emenda.
>
> Entregue: folha.png (ALVO e opções rotuladas) e poc.md com tabela: técnica | quanto da lacuna fechou, com a região que prova | custo a mais em ms | defeito visto | esforço para portar | veredito. Escolha UMA (ou uma combinação) ou NENHUMA, diga o que a POC não prova sobre o jogo real e liste os trechos a portar. Resposta final em até 250 palavras.

## Propostas
> Só leitura: não edite nem delegue. Imagens: ATUAL e ALVO, mesma cena. Código do efeito: <caminhos>. Lacunas abertas: <lista>. Técnicas pesquisadas: <tecnicas.md>. Já falhou: <lista>. Limites do dono: <lista>. Orçamento: <ms por quadro> em <hardware>. Proponha até 4 mecanismos distintos para as lacunas de maior impacto. Para cada: lacuna e região; técnica; onde no código (arquivo:função) e o que muda; implementação ou artigo existente que prove que funciona; custo estimado; risco; o que na foto o reprovaria. Nada genérico ("melhorar a luz" não vale). Ordene por impacto ÷ custo.

## Juízes
Escolha pela lacuna (todos começam com "Só leitura: não edite nem delegue."):

**Lacunas** (depois de cada alvo)
> 1ª imagem ATUAL, 2ª ALVO, mesma cena. Liste as até 8 diferenças que mais afastam o ATUAL do ALVO, por impacto. Ignore: <lista auditada>. Para cada: região (esq/centro/dir, alto/meio/baixo), o que se vê em cada imagem, mecanismo de render que explica, dificuldade (baixa/média/alta). Só o visível; nada genérico. Responda só JSON.

**Revisão da rodada** (padrão, todo lote)
> Imagens: ALVO, MELHOR e variantes, mesma cena, e recortes das regiões em disputa. Lacunas atacadas: <lista>. Limites do dono: <lista>. Para cada variante e lacuna: FECHOU, PARCIAL, ABERTA ou PIOROU, com a região que prova. Depois tente reprovar: o que piorou ante a MELHOR fora da lacuna e qual limite do dono foi violado? Passe também por TODOS os elementos, um a um: igual, melhorou ou PIOROU; um que piorou reprova a variante. Por fim: vencedora ou NENHUMA, e o próximo ajuste concreto. Afirmação sem região não vale. Até 200 palavras.

Mande recortes em tamanho real (`folha.py sheet --crop x,y,l,a`, em frações de 0 a 1): folha reduzida esconde defeito. NENHUMA é resposta válida e frequente.

**Escolha cega** (entre variantes, folha `--blind`)
> Linhas com letras são versões da mesma melhoria; colunas, as mesmas cenas; ALVO, se houver, é a direção. Pedido do dono: <frase>. Fora de crítica: <identidade>. Ordene as letras da melhor para a pior, com a região que decidiu cada posição. Alguma tem defeito que impede entregar? Até 120 palavras.

**Direção de arte** (sem alvo, ou visão geral)
> Cada linha é uma versão (ORIG, MELHOR, CAND); cada coluna, a mesma cena. Pedido do dono: <frase literal>. Fora de crítica: <identidade>. Notas 0-10, qual entregar e por quê, os 2 defeitos que mais incomodam e o ajuste concreto de cada um (o quê, onde, direção). Até 150 palavras.

**Auditor de bugs** (depois de mudança ampla)
> Linha ORIG e linha NOVO; cada coluna é a mesma cena no mesmo instante. Procure: elemento que deixou de parecer o que é; material ou cor trocada; objeto sem sentido; peça sumida, cortada, flutuando ou atravessada. NÃO são bugs: <lista>. Para cada: rótulo, erro, posição, gravidade. Sem bugs: responda "SEM BUGS".

Na reauditoria, entregue a lista anterior e peça SUMIU ou CONTINUA por item, mais os novos.

**Inventário** (fidelidade, fundos)
> Liste os elementos do ORIG com posição; para cada um, no NOVO: ok | mudou_material | mudou_cor | sumiu | deformado; liste o que sobrou. Responda só JSON.

**Comparação com demo/referência** (teto de qualidade)
> O NOVO parece <o jogo, modernizado> ou <jogo genérico>? Nota 0-100 de identidade; nota 0-100 de qualidade para NOVO e referência, por condição (ex.: sol, chuva). 6 mudanças de maior impacto, em ordem, concretas.
