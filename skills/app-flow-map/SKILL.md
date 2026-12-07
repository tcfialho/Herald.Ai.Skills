---
name: app-flow-map
description: Constrói um "mapa vivo" de todas as telas de uma aplicação — um canvas infinito no estilo infográfico/mapa de metrô em que cada tela é a aplicação rodando de verdade (iframe, não print), com as jornadas como linhas de metrô, conexões nascendo dos botões reais, tour guiado, modo vitrine e pôster — vestido com o design system da própria aplicação e um motivo-assinatura que faz qualquer um bater o olho e reconhecer o produto. Use sempre que o usuário pedir mapa de telas, sitemap visual, mapa de navegação, user flow, app flow, fluxo de telas, "todas as telas conectadas", infográfico das jornadas, mapa de metrô do app, pôster do produto ou apresentação das telas — mesmo que não diga "mapa".
---

# App Flow Map

Gera, dentro do projeto da aplicação, uma página `tools/mapa/` que mostra **todas as telas ao vivo** num canvas infinito:
jornadas = linhas de metrô, telas = estações, conexões = linhas finas que saem do elemento real que navega.
O motor está pronto em `assets/engine/`; o trabalho é **descobrir a aplicação**, **capturar a identidade dela** e
**preencher dois arquivos**: `theme.css` (cara) e `telas.js` (dados).

Por que ao vivo e não print: o mapa precisa refletir o produto sozinho. Se alguém muda um botão, a estação muda junto;
as conexões leem a posição atual dos elementos a cada 1,5 s. Print envelhece no dia seguinte.

## Fluxo

### 1. Entender como a aplicação roda
- Descubra como subir a aplicação localmente **sem backend real/sessão real** (modo demo, mocks, seed local).
  O mapa abre ~20 cópias da aplicação; se estiverem logadas de verdade, cliques gravam dados reais.
  Preencha `APP.isUnsafe(win)` para o mapa se recusar a rodar nesse caso.
- O mapa precisa ser servido **pela mesma origem** da aplicação (ex.: arquivo em `tools/mapa/` servido pelo
  mesmo dev server). Mesma origem é o que permite ler a posição dos elementos e rodar o `setup` de cada tela.
- Liste as telas e **como chegar em cada estado**: rota/URL ou chamada JS (abrir modal, preencher campo).
  Leia o código (rotas, funções `open*`/`show*`, `data-*` de navegação) — não invente.
- **Mapa completo = varredura do código, não dos prints.** Procure TODA transição (cada chamada que troca de tela,
  cada `leave`/`back`/`onClose`, cada overlay/modal/menu do Esc) e inclua os estados difíceis de alcançar: fim de
  fluxo, sucesso/vitória, erros, pausa, desistência, telas atrás de configuração ou de desbloqueio, abas e sub-telas.
  Estado difícil se simula **só na cópia do mapa** (ex.: preencher o resultado e chamar a tela de resultado da própria
  aplicação) e com gravação bloqueada (`Storage.prototype.setItem = () => {}` no setup): nada real é alterado.
- Não deduza regra de negócio pelo visual ("item apagado = não funciona"): teste no navegador antes de virar nota.

### 2. Capturar a identidade (o que faz o mapa "ser" daquela aplicação)
Leia `references/identity.md`. Em resumo:
- **Tokens reais**: cores, fontes, raios, sombras/brilhos do design system (variáveis CSS, tema, tailwind config).
  As cores das linhas vêm da paleta da aplicação; a capa usa a fonte e o gradiente da marca.
- **Um motivo-assinatura**: o elemento que, de relance, diz "isso é o app X" (forma do logo, padrão de fundo,
  tipografia marcante, brilho neon, grão, ilustração). Aplique-o no **formato dos marcadores** (`APP.marker`),
  no **fundo** (`--motif-bg`, bem sutil) e no **nome gigante** da capa (com o logo ao lado, `APP.logo`).
  Um motivo forte basta; três fracos viram ruído.
- **Proibido: auroras, névoas, nuvens, manchas de cor desfocadas** (blur grande atrás de seções/telas, radial-gradient
  difuso, "bokeh"). Parece nuvem suja e estraga o mapa inteiro — mesmo que um briefing peça "auroras", não use.
  Profundidade vem de sombra das telas e do fundo escuro liso (com motivo bem sutil), nunca de manchas de cor.
- **Brilho**: discreto parado; forte só no hover e na tela em uso. Halo de botão = anel fino, sem brilho espalhado.
- **Dose**: o infográfico traz elementos da aplicação, não vira a aplicação. Elegante, não carnaval: brilho e padrão
  com parcimônia, linguagem simples (tela, jornada), nada que apague títulos e números. Detalhes em `identity.md`.
- O resto da gramática (metrô, pílulas de vidro, callouts, tour) é do mapa e fica igual entre aplicações.

### 3. Modelar
- **Jornadas** (3–6 é o ideal; aplicação grande pode ter mais, cada uma na sua fileira) viram `LINES`: nome, objetivo
  em uma frase, cor da paleta, estações em ordem.
  Tela em mais de uma jornada vira baldeação automaticamente.
- **Telas** em `SCREENS` com `pos: [coluna, linha]`: estações de uma jornada na mesma linha da grade;
  a tela-hub (home) no centro, as jornadas irradiando. Erros numa linha acima/abaixo do ponto onde ocorrem.
- **Conexões** em `EDGES`: `[origem, seletor do elemento que dispara, destino, "toca em X", ícone, tipo]`.
  O seletor tem que existir na tela no estado do `setup` — confira no navegador.
- **Callouts** (`CALLOUTS`, 4–8): regras de negócio que não se veem na tela ("só aparece se…").
- **Disposição**: cada jornada numa fileira reta; a tela-hub no centro e as jornadas em fileiras acima/abaixo dela.
  Tela com abas/sub-telas (menu que deriva várias telas da mesma) vira **organograma**: o menu no meio e as filhas numa
  fileira abaixo, cada uma ligada ao item da barra — não uma fileira em sequência como se fosse um passo a passo.
- **Ícones das pílulas** vêm de `APP.iconLegend` (poucos, significado fixo, todos na legenda). Rótulo "escolhe X"
  para opção visível na tela; "aperta X" só para botão sem opção na tela. Use o nome que a tela mostra (mesmo em inglês)
  e não misture termos para a mesma coisa (ex.: "pista" × "Course Select").

### 4. Montar
1. Copie `assets/engine/*` para `tools/mapa/` do projeto; renomeie `telas.example.js` → `telas.js`.
2. Preencha `theme.css` e `telas.js`. Troque `__APP_NAME__` no `index.html`.
3. Adicione um comando simples (ex.: `"mapa": "<sobe em modo demo> --open /tools/mapa/"`) e uma linha na doc.

### 5. Verificar (antes de dizer que está pronto)
Leia `references/gotchas.md` — há armadilhas que fazem o mapa parecer quebrado sem estar.
- Print do mapa inteiro (F) **e prints de perto de cada região** (capa, cada seção, a tela-hub): telas carregaram?
  halos sobre os botões certos? números de seção legíveis? textos (pílulas, callouts) sem se sobrepor? nada cortado?
  Alguma área com névoa/mancha colorida ou fundo "lavado"? Se sim, remova a causa (blur/gradiente difuso).
  Algum título com tela/linha por cima? Distâncias título↔tela iguais entre as jornadas?
- Console sem erros; todos os seletores de `EDGES`/`CALLOUTS` encontrados (halos = nº de edges).
- Rode `mapaCheck()` no console do mapa (depois das fontes carregarem): tem que voltar `[]`. Ele lista toda pílula,
  nota ou título que encosta numa tela — não confie só no olho, o print pode esconder sobreposições pequenas.
- Rode `mapaLinhas()`: tem que voltar `[]` (nenhum trilho/conexão passando atrás de tela).
- Texto × texto: nenhuma pílula, nota, título ou capa sobrepostos entre si. No console:
  `(e=>e.flatMap((a,i)=>e.slice(i+1).filter(b=>{const r=a.getBoundingClientRect(),s=b.getBoundingClientRect();return r.left<s.right&&s.left<r.right&&r.top<s.bottom&&s.top<r.bottom}).map(b=>a.textContent+' × '+b.textContent)))([...document.querySelectorAll('.pill,.callout,.sec,.cover')])` → `[]`.
- Toda seta tem pílula e a pílula fica **colada na própria linha** (meça a distância até o caminho; solta no vão = erro).
- Fotos: nenhuma tela preta nem "carregando" depois da 1ª volta; cópias sem som; no máximo `refreshSlots` + 1 cópias abertas.
- Para ver uma região de perto: `mapaVer(['idA','idB'])` enquadra essas telas.
- Confira também que **nenhuma pílula quebrou em 2 linhas**: no console,
  `[...document.querySelectorAll('.pill')].filter(p => p.offsetHeight > 50).map(p => p.textContent)` tem que voltar `[]`.
  Se alguma quebrar, **aumente o vão entre telas** (`COL` e `ROW` juntos, mantendo os vãos iguais) ou encurte o rótulo —
  a quebra em 2 linhas é só a rede de segurança do código, não o visual aceito.
- Clique numa tela (só aproxima, não interage), clique numa pílula (vai até a tela de destino; ⌫ volta),
  hover numa pílula/linha (acende origem, linha e destino), V (vitrine), destaque de jornada (hover na legenda).
- Altere um texto na aplicação e confira que a estação muda sozinha; desfaça a alteração.
- Peça revisão de código se o usuário costuma pedir.

## Preferências do usuário (aprendidas na iteração de um mapa real)
Siga estas sem precisar perguntar — foram decididas e testadas:
- **Ao vivo, nunca print — mas não interativas.** Telas são a aplicação rodando (iframe) para sempre refletirem a UX
  e o design atuais; o usuário não precisa clicar dentro delas (iframes inertes, clique só aproxima a câmera).
- **Pílulas são atalhos**: clicar em "toca em…" leva a câmera até a tela de destino (ela pisca ao chegar) e
  Backspace volta. Ninguém deve precisar arrastar procurando a tela.
- **Conexões chegam no meio do lado da tela**, perpendiculares, com um trecho reto antes de encostar — nunca
  rentes à borda nem no cantinho (se confundem com a borda). Várias chegadas no mesmo lado se espalham pelo terço do meio.
- **Chegada pelo caminho mais curto e sem disputar lado**: origem noutra fileira → entra por cima/baixo da tela
  (por baixo, fora do centro, porque ali ficam marcador e nome); mesma fileira → pela lateral virada para a origem.
  Pode passar atrás do nome da tela: o nome fica por cima (camada acima e fundo recortando a linha).
  Ao olhar os prints, procure seta dando a volta ou chegando colada em outra: é sinal de lado errado.
- **Toda conexão mostra o sentido sempre** (sem precisar de hover): pontinho **branco** correndo da origem ao destino
  (na cor da linha fina some). Na pontilhada, os pontos andam e 1 a cada 10 fica branco, andando junto.
- **Navegar sem atrito**: cursor de mão (agarrar/arrastando) no mapa todo, nada de texto selecionável.
  Redimensionar a janela não mexe na câmera (o diagrama fica onde estava; o resto se alcança arrastando).
- **O traço é o significado e nunca muda**: cheio = leva a outra tela, pontilhado = abre uma janela por cima, cor coral = erro.
  Só um tipo de traço quebrado no mapa inteiro (pontilhado e tracejado juntos confundem: o usuário não distingue).
  O hover só engrossa e acende; nunca troca o traço (o usuário leu tracejado-no-hover como outro tipo de conexão).
  Legenda com frases claras do que acontece ("Abre uma janela por cima", não "Abre por cima"). Botão que fecha
  uma janela e mostra a tela de baixo é conexão comum (traço cheio) para essa tela.
- **Hover explica a conexão**: passar o mouse na pílula ou na linha acende a linha (mais grossa e mais clara), o
  botão de origem e a tela de destino — sem apagar nem esmaecer as demais (o usuário não gosta de esmaecer).
- **Elegante, não carnaval.** "Maquiagem que realça, não que esconde": traga elementos da aplicação (fonte, logo,
  ícone, forma, cores) em poucos lugares; o infográfico não vira o app.
- **Sem auroras/névoas/manchas desfocadas.** Fundo escuro liso da aplicação + motivo a ~5–6% de opacidade.
- **Brilho**: telas discretas paradas, brilho forte só no hover e na tela em uso; halo de botão = anel fino que respira.
- **Linguagem simples**, sem jargão de metrô: tela, tela em várias jornadas, jornada, leva a outra tela, abre por cima.
- **Logo da aplicação ao lado do nome** na capa; nome na fonte mais característica da marca, com o gradiente do logo.
- **Ícones/marcadores no formato-assinatura** do app (ex.: um hexágono) — isso agradou muito.
- **Textos com tamanho de pôster**, não de interface: o mapa é visto de longe/zoom baixo. Mínimos no canvas (tela de 360x780):
  nome da tela 26px (não maior: compete com a tela), meta/mono 16px, objetivo da jornada 40px, meta da jornada 20px,
  pílulas 20px, callouts 18px, frase da capa 48px. Hierarquia: título da tela > linha de meta, sem gritar.
- **Distribuição harmônica, não "mudar por mudar"**: telas no tamanho real do aparelho (sem distorcer a proporção);
  vão horizontal entre telas de 360px, igual ao vão vertical entre o fim do rótulo e a tela de baixo. É o padrão
  aprovado: com ele a pílula mais longa comum ("toca em Entrar com Google") cabe numa linha. Só texto maior que o vão
  quebra em 2 linhas (limite de segurança), nunca invade a tela vizinha. Ao mexer em tamanho de texto, reavalie os vãos e confira colisões.
- **Títulos das jornadas** na ponta da fileira da própria jornada, centralizados na altura das telas e sempre à mesma
  distância (160px) da tela da ponta — nunca no meio dos vãos (onde passam conexões) nem com tela por cima.
  O motor posiciona sozinho; só use `header: [col, linha]` se a heurística falhar.
- **Nada por cima das telas**: pílula, nota e título nunca encostam numa tela (a pílula explica a tela de onde sai,
  não a vizinha). A pílula tem largura máxima = vão entre telas e quebra em 2 linhas com cantos de 22px se precisar.
- **Legibilidade acima de efeito**: números de seção, títulos e rótulos sempre legíveis; nada cortado; nada sobreposto
  (pílula × callout, linhas atravessando telas).
- **Ajuste pontual.** Quando o usuário diz que está "90% bom", corrija só o apontado, com prints da tela inteira
  e de perto de cada região antes e depois — não redesenhe.
- **Mostre, não descreva**: entregue prints (geral + regiões) e diga o que mudou em linguagem leiga.

## Preferências aprendidas no mapa do Virtua Racing (valem para qualquer aplicação)
- **Fotos por padrão, ao vivo só sob o mouse.** Cada tela mostra uma foto tirada dentro da própria cópia; o mapa só abre a
  aplicação ao vivo na tela sob o mouse (ou clicada/no tour) e volta à foto ao sair. Fotos guardadas (IndexedDB do mapa):
  a 2ª visita abre na hora. Atualizar é **manual**: só o botão **⟳ Atualizar fotos** refaz (nada de refazer sozinho
  por tempo ou porque o setup mudou); automático só para tela que ainda não tem foto nenhuma. Motivo: ~20 cópias ao vivo estouram o limite de
  contextos WebGL (telas pretas) e pesam; o usuário prefere estático a preto ("melhor atualizar pouco que preto").
- **Nunca tela preta**: foto escura é descartada (fica a anterior); cópia que perde o WebGL volta para a foto.
- **Cópias mudas**: o mapa nunca toca som (áudio vazando foi reclamado na hora).
- **Nenhuma linha atrás de tela.** Quando o caminho direto cruza uma tela, a linha segue pelos corredores entre as telas,
  cada uma na sua faixa; muitas linhas uma por cima da outra também é defeito.
- **Saída pela borda virada para o destino**: item na metade de baixo da tela com destino abaixo sai por baixo (idem cima),
  desce reto até o corredor e a pílula fica nesse trecho; várias saídas na mesma borda = pílulas em escada.
- **Tela em várias jornadas tem OUTRO FORMATO**, não só outro preenchimento: comum = formato-assinatura do app cheio na cor
  da jornada com número escuro; várias jornadas = círculo escuro com anel branco grosso e número branco (baldeação do
  metrô), do mesmo tamanho. Em tamanho pequeno só preenchimento/detalhe não se distingue (usuário não viu diferença);
  faixa colorida grande ficou feia. A legenda desenha os dois exatamente como no mapa.
- **Nada de número sem significado**: marcadores e rótulos não levam o índice da tela ("Tela 04" é só a ordem do arquivo
  e confundiu). Números só onde significam algo (ex.: nº da jornada = legenda = tecla).
- **Legenda completa e só com o que existe**: tudo o que aparece no mapa (tipos de traço, marcadores, ícones das pílulas)
  está na legenda, e nada que não aparece (sem "erro" se não há conexão de erro). Legenda **minimizável** (lembra a escolha).
- **Capa no canto de cima à esquerda**, alinhada com a tela mais à esquerda e com a mais alta; nada fica atrás da legenda
  (o "ver tudo" enquadra só a área à direita dela).
- **Não mexer na aplicação**: o mapa é ferramenta à parte (pasta própria, fora do build); ganchos só nas cópias do mapa.
- **Testar sem incomodar**: nada de janela de navegador pipocando nem pedido de permissão a cada teste (use uma instância
  própria e uma conexão só; headless se o usuário liberar). Editar arquivos do mapa recarrega a aba que o usuário está
  vendo (dev server): agrupe as edições e avise.

## Entrega
Diga ao usuário: o comando para abrir, os atalhos (arrastar, roda, mouse em cima abre ao vivo, clique na tela aproxima, clique na pílula vai até a tela, ⌫ volta, T/←→/1–9, V, F, P, Esc, ⟳ Atualizar fotos, – minimiza a legenda),
qual foi o motivo-assinatura escolhido e por quê, e onde editar (`tools/mapa/telas.js` e `theme.css`).
