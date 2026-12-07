// Dados do mapa. O motor (mapa.js) lê só este arquivo e theme.css: ajuste aqui quando a aplicação mudar.
export const APP = {
  name: 'Nome',                               // vai gigante na capa
  logo: '',                                   // SVG do logo (opcional), ao lado do nome na capa
  tagline: 'Frase da marca. Cada tela abaixo é a aplicação rodando de verdade.',
  kicker: 'Mapa do produto · ao vivo',
  screen: { width: 360, height: 780 },        // viewport de cada tela (mobile 360x780; desktop ex.: 1280x800)
  marker: 'circle',                           // formato-assinatura dos marcadores: circle | hexagon | square | diamond
  interchangeColor: '#FFFFFF',                // cor da baldeação (tela em várias jornadas)
  errorColor: '#FF6B6B',
  keyPath: { from: 'home', to: 'checkout', label: 'toques até a compra' }, // estatística-chave da capa
  url: id => '/?mapa=' + id,                  // URL de cada tela (mesma origem do mapa!)
  beforeLoad: () => {},                       // ex.: localStorage.setItem('onboarded', '1')
  afterLoad: (win, id) => {},                 // ex.: esconder dicas/tooltips que atrapalham
  isUnsafe: win => false,                     // true se a tela estiver ligada a backend/sessão real
  refreshSlots: 3,                            // cópias abertas ao mesmo tempo para tirar fotos (cada uma gasta contextos WebGL)
  // O ícone de cada pílula diz o TIPO de ação e aparece na legenda. Poucos ícones, significado fixo no mapa inteiro.
  // Não use seta (→) para "apertar": seta sugere direção. 'button' = círculo com ponto (botão).
  iconLegend: [
    ['pointer', 'Escolhe uma opção da tela'],
    ['check', 'Confirma a escolha'],
    ['button', 'Aperta um botão'],
    ['sparkles', 'Acontece sozinho']
  ]
};

// Jornadas = linhas de metrô. O título se posiciona sozinho; header: [coluna, linha] força uma posição (raro).
export const LINES = [
  { id: 'compra', name: 'Compra', color: '#7C5CFF', goal: 'Do produto ao pagamento.', stations: ['home', 'produto', 'checkout'] }
];

// pos: [coluna, linha] na grade. setup: JS (texto) que roda DENTRO da tela para abri-la no estado certo.
// - Ao terminar, o setup marca window.__mapaReady = true (o mapa só fotografa depois disso).
// - Declare as áreas de onde saem as conexões como  const SPOTS = { nome: [x1, y1, x2, y2] }  (px da tela) e crie
//   div[data-mapa="nome"] nessas áreas: o mapa lê SPOTS mesmo com a tela em foto, sem abrir a aplicação.
// - Ganchos opcionais: window.__mapaBeforeSnap (desenhar o quadro antes da foto) e window.__mapaMute (silenciar).
// - Opcionais por tela: url (outra URL só para ela), slow: true (fica por último na 1ª volta de fotos),
//   keepLive: true (sempre ao vivo; evite — gasta contextos WebGL).
export const SCREENS = {
  home: { name: 'Início', pos: [0, 0], setup: '' },
  produto: { name: 'Produto', pos: [1, 0], setup: "openProduct(1)" },
  checkout: { name: 'Checkout', pos: [2, 0], setup: "openCheckout()" }
};

// [origem, seletor CSS do elemento que dispara, destino, rótulo, ícone, tipo ('' | 'modal' | 'erro')]
// Rótulo: "escolhe X" quando X é uma opção visível na tela; "aperta X" só para botão sem opção na tela.
// Ícone: um dos de APP.iconLegend (o significado tem que bater com o rótulo).
export const EDGES = [
  ['home', '.card', 'produto', 'escolhe um produto', 'pointer'],
  ['produto', '[data-buy]', 'checkout', 'confirma Comprar', 'check']
];

// [tela, seletor, texto curto]
export const CALLOUTS = [
  ['checkout', '[data-pay]', 'Só aparece se o carrinho > R$ 200.']
];
