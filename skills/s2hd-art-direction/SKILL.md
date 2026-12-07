---
name: s2hd-art-direction
description: Modernizar bosses, inimigos, objetos e elementos de cenário do Sonic 2 HD/SonicOrca, preservando o desenho original e o acabamento autoral do jogo. Usar para criar, revisar e integrar arte coerente com cada fase.
---

# Direção de arte do S2HD

Produza um elemento que pareça desenhado pelo próprio autor: identidade do original,
acabamento e proporções compatíveis com a arte HD existente. O caso aprovado está
em [references/metropolis-example.md](references/metropolis-example.md). Consulte-o
ao iniciar uma família de objetos ou quando o resultado estiver genérico.

## Referências com papéis definidos

1. Identifique o asset realmente consumido pelo jogo: textura, animações, escala,
   orientação, pivots, baseline dos pés, colisões, camadas e dependências.
2. Inspecione dois ou três bons assets autorais da mesma família e uma captura
   deles no jogo. Compare silhueta, contornos, luz, volumes, materiais e detalhes.
3. Obtenha o desenho original legível. Com uma ROM fornecida pelo usuário, extraia
   sprites usando mapeamentos e paletas corretos, conferindo os bytes utilizados.
   Amplie pixel art por nearest-neighbor para análise. Não chame uma imagem da
   internet de extração da ROM.
4. Consulte imagens externas para corroborar o original e vídeos acessíveis para
   compreender o desenho do autor. Se um vídeo estiver bloqueado, informe isso e
   prossiga com referências disponíveis; não presuma seu conteúdo.

O **original define a identidade**, a **arte HD autoral define o estilo** e a
**captura do jogo define escala e composição**. Evite muitas referências
conflitantes ou arte de outro jogo que mude a linguagem visual.

## Conceito antes da construção final

Use a skill/ferramenta `imagegen` disponível, com referências do original e da arte
HD do autor. Inspecione as imagens locais antes de passá-las à ferramenta e indique
explicitamente o papel de cada uma no prompt.

Preserve anatomia, silhueta, proporções, cores e partes identificadoras, como armas,
lentes e articulações. Descreva o acabamento observado nas referências; pedir
apenas "HD" ou "bonito" não estabelece uma direção de arte.

No S2HD, busque curvas precisas, volumes legíveis, gradientes controlados, reflexos
desenhados, oclusão limpa e detalhes intencionais. Evite ícones achatados, formas
SVG genéricas com contornos grossos, sujeira aleatória, excesso de brilho ou
aparência de render 3D incompatível com o jogo. Derive materiais do elemento:
plantas, rocha e tecido não devem virar cromo porque o exemplo aprovado é um boss.

Faça pelo menos duas rodadas de análise e revisão. Na primeira, compare o conceito
com as referências e identifique diferenças concretas. Na segunda, revise as peças
finais e sua composição em execução. Se alterar algo depois, repita a validação
afetada. Uma imagem gerada não está automaticamente aprovada.

## Componentes e acabamento

- Planeje peças e estados antes do atlas: corpo, cabeça, armas, projéteis, efeitos,
  movimento, ataque, dano e transformação, conforme o elemento. Um pôster bonito
  não substitui componentes de animação.
- Preserve peças autorais quando forem realmente o mesmo objeto. Usar as animações
  existentes de Robotnik no cockpit novo conserva expressões e identidade; copiar
  uma máquina diferente apenas por conveniência pode mudar o desenho original.
- Quantidades e posições dinâmicas pertencem ao código. Para sete esferas, gere
  uma esfera boa e crie sete entidades, sem depender da contagem de um conceito.
- Peça transparência quando necessária e preserve o alpha. Confira sobre fundos
  claros e escuros. Visualizadores podem mostrar RGB escondido em alpha zero:
  isso não prova um halo. Use `scripts/inspect_alpha.py` para gerar composições de
  diagnóstico sem alterar a imagem de produção. Não corte todas as bordas suaves
  com um limiar global para corrigir um defeito que não foi comprovado.
- Vetorize quando isso melhorar edição e qualidade. Construa curvas, volumes e
  materiais sobre o conceito aprovado e compare o resultado. Não empobreça o
  desenho para obter um SVG. Um SVG contendo só um PNG não é uma vetorização.
  Quando raster for o melhor resultado autorizado, mantenha-o e informe isso.
- Em terreno modular, preserve limites, UVs e endpoints. Não gere um atlas inteiro
  livremente e suponha que encaixa. Prefira desenho vetorial para peças de precisão
  e confira a repetição no cenário composto.

## Integração ao alvo oficial

Guarde conceitos selecionados, componentes e prompts no projeto; não deixe a fonte
apenas no diretório da ferramenta. Mantenha fontes vetoriais reais quando existirem.
Tentativas rejeitadas, capturas e diagnósticos ficam em `.temp/`, ignorada pelo Git,
ou no diretório de evidências já adotado pelo projeto.

Integre texturas, grupos de animação e dependências ao produto. Preserve pivots,
baseline, escala e alinhamento. Um sprite maior pode exigir ajuste da origem de
desenho, não alteração do terreno. Quando necessário, componha cockpit traseiro,
personagem e borda frontal em camadas separadas para preservar rosto e oclusão.

No SonicOrca, confira as convenções de recursos e reflexão do editor. Propriedades
calculadas somente de leitura podem ser acessadas antes de a fase existir e
copiadas como propriedades graváveis; use o tratamento local adequado, como
`HideInEditor`. Isso precisa ser verificado na execução, não só no build.

## Validação visual e funcional

1. Compile o alvo oficial; só execute se o build tiver sucesso. Confira manifesto
   e conteúdo empacotado quando aplicável, para não testar uma textura antiga.
2. Capture o elemento junto do personagem e do cenário. Examine escala, leitura,
   transparência, recortes, oclusão, orientação e a relação com a colisão.
3. Exercite estados afetados por inputs reais: movimento, ataques, dano, peças
   destacadas, transformação e derrota. Saúde forçada ou flag de vitória não
   comprova combate. Se começar perto do encontro para isolá-lo, declare o limite.
4. Em cenários, divida a captura composta em seis regiões. Revise junções, linhas
   quebradas, frestas coloridas, padrões embolados, contraste e separação de planos.
5. Em automação desktop, envie teclas somente com a janela do jogo em foco. Não
   aceite área de trabalho, diálogos de erro ou outro programa como evidência.
   Pare os inputs na próxima fase, salvo se ela também estiver no escopo.

Informe fontes, assets integrados, revisões realizadas, comportamento observado
e limites restantes. Aprovação do usuário confirma a direção visual; não comprova
automaticamente todos os estados ou a travessia da fase inteira.
