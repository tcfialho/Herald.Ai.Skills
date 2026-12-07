# Armadilhas (aprendidas na prática)

- **Navegador de testes sem foco não desenha.** Chromium em janela oculta/minimizada para o `requestAnimationFrame`:
  a aplicação parece vazia sem estar. Via CDP: `Emulation.setFocusEmulationEnabled {enabled:true}` na mesma conexão
  do print. Eventos de mouse do CDP também esperam frame — prefira disparar `PointerEvent` dentro da página.
- **Vitrine em 3D esgota a GPU** com ~20 iframes (retângulos em branco no meio do canvas). O motor usa isométrico 2D
  (`rotate + skewX + scaleY`) e esconde as conexões finas na vitrine. Não volte para `rotateX/translateZ`.
- **Conexões por cima das telas** cobrem botões da tela vizinha. O motor desenha a conexão atrás das telas e só o
  trecho botão→borda na frente; a pílula fica no vão logo após a saída. Deixe ~200 px de vão entre colunas.
- **Redesenhar sempre** reinicia as animações dos halos. O motor só redesenha quando alguma posição muda.
- **`setup` via `eval`**: variáveis `const`/`let` globais da aplicação não ficam em `window`; uma função passada de
  fora não as enxerga. Por isso o `setup` é texto. Se o estado depende de timer (toast que some), reexiba com `setInterval`
  sem clicar em botões (clicar atrapalha quem estiver usando a tela).
- **Backend real**: com sessão real, as telas gravam dados. `APP.isUnsafe` bloqueia o mapa; rode em modo demo/mock.
- **Mesma origem** é obrigatória (posição dos elementos e `setup`). Servir o mapa por outro servidor quebra tudo em silêncio.
- **Telas não interativas**: iframes com `inert` e `pointer-events: none`, com uma película por cima; o clique só
  aproxima a câmera. Assim a estação nunca sai do estado do `setup` e o pan funciona em cima das telas.
- **Pílula colada na tela**: quando o destino fica bem acima/abaixo, a conexão subia rente à borda e a pílula ficava
  em cima da tela. O motor afasta a conexão 30 px da borda e ancora a pílula no ponto de saída, alinhada para fora.
- **Várias saídas na mesma altura** (barra de navegação): as pílulas se empilham rumo ao meio da tela (nunca para
  cima dos trilhos). Saídas por cima/baixo põem a pílula ao lado da linha, no meio do vão entre linhas.
- **Largura medida antes da fonte carregar**: a pílula era medida com a fonte reserva (mais estreita) e crescia
  para dentro da tela vizinha quando a fonte real chegava. Hoje: `max-width` no CSS (= vão), pílula da esquerda
  ancorada pela ponta direita e redesenho em `document.fonts.ready`.
- **Linha rente à borda do destino**: a rota terminava com um trecho vertical exatamente sobre a borda da tela. O motor
  agora chega no meio do lado, perpendicular, via um ponto de aproximação 46px antes da borda.
- **Seta dando a volta para entrar de lado**: a chegada era escolhida pelo ângulo; vinda de cima, a seta descia e
  dobrava para entrar na lateral, colada em outra seta. Hoje `entrySide`: fileira acima → topo; senão lateral.
- **Desempenho**: o custo quase todo é o ciclo de renderização das ~20 telas a cada quadro de animação (medido:
  sem animações ~0, com elas ~18% da thread principal). Pausar animações dentro das telas fora da vista não ajudou
  (testado e removido). O JS do mapa é barato; não complique otimizando-o.
- **Tracejado no hover**: o hover trocava o traço e parecia outro tipo de conexão. O hover só engrossa/acende.
- **mapaCheck com câmera forçada**: se você mudar o transform do `#world` na mão (para print de região), rode o
  `mapaCheck()` antes ou com a câmera do próprio mapa (F); senão ele acusa falsos positivos.
- **Callout × pílula**: o callout vai para o lado oposto da tela quando colide com uma pílula; texto nunca sobre texto.
- **Seletores frágeis**: prefira `data-*` e ids; confira que existem no estado do `setup` (halo faltando = seletor não achado).
- **Limite de WebGL (~16 contextos por navegador)**: cada cópia de app 3D abre 2–5; com muitas telas ao vivo as mais
  antigas ficam pretas. Por isso fotos + revezador (`refreshSlots`) + ao vivo só sob o mouse. Não aumente o limite com flag.
- **Foto preta de WebGL**: sem `preserveDrawingBuffer` o canvas está vazio fora do quadro. Desenhe o quadro e copie na mesma
  tarefa: o setup define `window.__mapaBeforeSnap` (ex.: a função de render da aplicação).
- **Janelas HTML por cima (menu, aviso) somem da foto** se só os canvas forem copiados: o motor clona as camadas fixas com os
  estilos calculados e desenha via SVG foreignObject. Barras de rolagem do clone são escondidas.
- **Primeira tecla perdida** na abertura/transição de tela: ande pelo menu conferindo o estado (ex.: cursor atual) a cada
  tecla, em vez de mandar N teclas às cegas.
- **Teclas no lugar errado viram outra coisa** (ex.: cair num modo de reatribuir botão): prefira chamar a função/estado da
  aplicação; tecla só quando não houver gancho.
- **Navegador do usuário pede permissão a cada conexão CDP** (Chrome recente): não conecte de novo a cada teste; use uma
  instância própria (perfil em `.temp/`) ou headless quando liberado. Janela oculta/minimizada pode não desenhar
  (Electron oculto cai para ~1 fps; Wayland ignora "minimizada").
- **Dev server recarrega o mapa a cada edição**: o teste em andamento e a aba do usuário reiniciam (fotos recomeçam).
- **Som vazando das cópias**: silenciar só no 'load' é tarde (a aplicação cria o áudio antes). O motor abre cada cópia
  com `allow="autoplay 'none'"` e troca AudioContext/resume/play por versões mudas assim que o documento dela existe.
- **Pílula solta do traço**: acontecia quando a linha virava logo após sair; o motor agora sobe/desce reto até o corredor
  e ancora a pílula nesse trecho.
- **Busca automática de disposição é lenta e caótica**: resolva cruzamentos no traçado (corredores) e use a grade só para
  legibilidade (jornadas em fileiras, organograma para abas).
