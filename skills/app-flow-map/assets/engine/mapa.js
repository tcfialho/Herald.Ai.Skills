// Mapa vivo de telas: canvas infinito com as telas rodando de verdade (iframes da aplicação, mesma origem).
// Linhas de metrô = jornadas; conexões nascem do elemento real de cada tela (posição lida ao vivo).
// Motor genérico: identidade visual em theme.css, dados e ganchos da aplicação em telas.js.
import { APP, LINES, SCREENS, EDGES, CALLOUTS } from './telas.js';

const W = APP.screen?.width ?? 360, H = APP.screen?.height ?? 780;
// Vão de 360px entre telas (horizontal e vertical iguais): a pílula mais longa cabe numa linha sem invadir a vizinha.
const COL = W + 360, ROW = H + 530, MARKER_GAP = 62, CORNER = 46;
const ERROR = APP.errorColor ?? '#FF6B6B', INTERCHANGE = APP.interchangeColor ?? '#FFFFFF';
const REFRESH_MS = 1500;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const $ = s => document.querySelector(s);
const NS = 'http://www.w3.org/2000/svg';
const svgEl = (tag, attrs) => { const el = document.createElementNS(NS, tag); for (const k in attrs) el.setAttribute(k, attrs[k]); return el; };
const html = (tag, cls, text) => { const el = document.createElement(tag); if (cls) el.className = cls; if (text) el.textContent = text; return el; };

// Ícones (Lucide, traço 2px).
const ICON = {
  button: 'M12 4a8 8 0 1 0 0 16a8 8 0 1 0 0-16ZM12 9.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5Z', // botão do controle (círculo com ponto): ação sem direção
  login: 'M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3', plus: 'M5 12h14M12 5v14', check: 'M20 6 9 17l-5-5',
  arrow: 'M5 12h14m-7-7 7 7-7 7', alert: 'm21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3M12 9v4M12 17h.01',
  sparkles: 'M9.94 15.5A2 2 0 0 0 8.5 14.06l-6.13-1.58a.5.5 0 0 1 0-.96L8.5 9.94A2 2 0 0 0 9.94 8.5l1.58-6.13a.5.5 0 0 1 .96 0L14.06 8.5A2 2 0 0 0 15.5 9.94l6.13 1.58a.5.5 0 0 1 0 .96L15.5 14.06a2 2 0 0 0-1.44 1.44l-1.58 6.13a.5.5 0 0 1-.96 0z',
  sliders: 'M21 4h-7M10 4H3M21 12h-9M8 12H3M21 20h-5M12 20H3M14 2v4M8 10v4M16 18v4',
  radio: 'M4.9 19.1C1 15.2 1 8.8 4.9 4.9M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5M19.1 4.9C23 8.8 23 15.1 19.1 19M12 12h.01',
  search: 'M21 21l-4.3-4.3M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Z',
  pointer: 'M9.04 9.04a.5.5 0 0 1 .65-.65l11 4.5a.5.5 0 0 1-.07.95l-4.32 1.14a2 2 0 0 0-1.43 1.43l-1.14 4.32a.5.5 0 0 1-.95.07zM14 4.1 12 6M5.1 8l-2.9-.8M6 12l-1.9 2M7.2 2.2 8 5.1',
  heart: 'M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z',
  user: 'M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z', message: 'M7.9 20A9 9 0 1 0 4 16.1L2 22Z',
  more: 'M5 12h.01M12 12h.01M19 12h.01', sticker: 'M15.5 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V8.5ZM14 3v4a2 2 0 0 0 2 2h4',
  pencil: 'M21.17 6.81a1 1 0 0 0-3.98-3.98L3.84 16.17a2 2 0 0 0-.5.83l-1.32 4.35a.5.5 0 0 0 .62.62l4.35-1.32a2 2 0 0 0 .83-.5zM15 5l4 4'
};
const icon = name => '<svg viewBox="0 0 24 24"><path d="' + (ICON[name] || ICON.arrow) + '"/></svg>';

// Marcador de estação no formato-assinatura da aplicação (APP.marker: 'circle' | 'hexagon' | 'square' | 'diamond').
function markerPoints(x, y, r) {
  const sides = { hexagon: [6, -90], square: [4, 45], diamond: [4, 0] }[APP.marker];
  if (!sides) return null;
  const [n, start] = sides;
  return Array.from({ length: n }, (_, i) => { const a = (start + i * 360 / n) * Math.PI / 180; return (x + r * Math.cos(a)).toFixed(1) + ',' + (y + r * Math.sin(a)).toFixed(1); }).join(' ');
}
const markerShape = (x, y, r, attrs) => { const pts = markerPoints(x, y, r * 1.12); return pts ? svgEl('polygon', { points: pts, ...attrs }) : svgEl('circle', { cx: x, cy: y, r, ...attrs }); };
const markerSvg = (x, y, r, attrs) => markerShape(x, y, r, attrs).outerHTML;

// ---------- Geometria ----------
const ids = Object.keys(SCREENS);
const box = id => ({ x: SCREENS[id].pos[0] * COL, y: SCREENS[id].pos[1] * ROW, w: W, h: H });
const marker = id => { const b = box(id); return { x: b.x + W / 2, y: b.y + H + MARKER_GAP }; };
const LINES_OF = Object.fromEntries(Object.keys(SCREENS).map(id => [id, LINES.filter(l => l.stations.includes(id))]));
const linesOf = id => LINES_OF[id] ?? [];
const colorOf = id => (linesOf(id).length > 1 ? INTERCHANGE : linesOf(id)[0]?.color || ERROR);
const outgoing = id => EDGES.filter(e => e[0] === id).length;

// Rota de metrô: só retas e 45°.
function route(a, b) {
  const dx = b.x - a.x, dy = b.y - a.y, sx = Math.sign(dx), sy = Math.sign(dy);
  if (Math.abs(dx) >= Math.abs(dy)) {
    const run = (Math.abs(dx) - Math.abs(dy)) / 2;
    const p1 = { x: a.x + sx * run, y: a.y };
    return [a, p1, { x: p1.x + sx * Math.abs(dy), y: b.y }, b];
  }
  const run = (Math.abs(dy) - Math.abs(dx)) / 2;
  const p1 = { x: a.x, y: a.y + sy * run };
  return [a, p1, { x: b.x, y: p1.y + sy * Math.abs(dx) }, b];
}
// Caminho com cantos arredondados.
function roundedPath(points) {
  const pts = points.filter((p, i) => i === 0 || p.x !== points[i - 1].x || p.y !== points[i - 1].y);
  let d = 'M' + pts[0].x + ' ' + pts[0].y;
  for (let i = 1; i < pts.length - 1; i++) {
    const p = pts[i], a = pts[i - 1], n = pts[i + 1];
    const la = Math.hypot(p.x - a.x, p.y - a.y), ln = Math.hypot(n.x - p.x, n.y - p.y);
    const r = Math.min(CORNER, la / 2, ln / 2);
    d += ' L' + (p.x - (p.x - a.x) / la * r) + ' ' + (p.y - (p.y - a.y) / la * r) + ' Q' + p.x + ' ' + p.y + ' ' + (p.x + (n.x - p.x) / ln * r) + ' ' + (p.y + (n.y - p.y) / ln * r);
  }
  const last = pts[pts.length - 1];
  return d + ' L' + last.x + ' ' + last.y;
}
// ---------- Corredores: nenhuma linha passa atrás de tela ----------
// Entre as telas sempre há corredores livres: 360px entre colunas e a faixa abaixo dos nomes entre fileiras.
// Quando o caminho direto (retas e 45°) atravessaria alguma tela, a linha segue pelos corredores, cada uma na sua faixa.
const LABEL_BAND = 150;                                                        // nome e meta da tela, abaixo dela
const rowOf = y => Math.floor(y / ROW), colOf = x => Math.floor(x / COL);
const rowGutter = r => r * ROW + H + LABEL_BAND + (ROW - H - LABEL_BAND) / 2;  // y do corredor abaixo da fileira r
const colGutter = c => c * COL + W + (COL - W) / 2;                            // x do corredor à direita da coluna c
const underScreen = p => { const c = colOf(p.x); return p.x >= c * COL - 2 && p.x <= c * COL + W + 2; };
function blocked(points, skip) {
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1], b = points[i], n = Math.max(1, Math.ceil(Math.hypot(b.x - a.x, b.y - a.y) / 20));
    for (let k = 0; k <= n; k++) {
      const x = a.x + (b.x - a.x) * k / n, y = a.y + (b.y - a.y) * k / n;
      for (const id of ids) {
        if (skip.includes(id)) continue;
        const s = box(id);
        if (x > s.x - 10 && x < s.x + W + 10 && y > s.y - 10 && y < s.y + H + LABEL_BAND) return true;
      }
    }
  }
  return false;
}
// Leva o ponto até o corredor mais próximo: debaixo/acima de uma tela vai na vertical até o corredor de fileira;
// ao lado de uma tela já está num corredor de coluna.
function toCorridor(p, lane) {
  if (underScreen(p)) { const r = rowOf(p.y), below = p.y - r * ROW > H / 2; return { p: { x: p.x, y: rowGutter(below ? r : r - 1) + lane }, kind: 'row' }; }
  const c = Math.floor((p.x - W) / COL); return { p: { x: colGutter(c) + lane, y: p.y }, kind: 'col' };
}
function corridorPath(a, b, lane) {
  const s = toCorridor(a, lane), e = toCorridor(b, lane), S = s.p, E = e.p, mid = [];
  const colNear = (x, toward) => { const c = colOf(x); return (toward < x ? colGutter(c - 1) : colGutter(c)) + lane; };
  const rowNear = (y, toward) => { const r = rowOf(y - H - LABEL_BAND); return (toward < y ? rowGutter(r - 1) : rowGutter(r)) + lane; };
  if (s.kind === 'row' && e.kind === 'row') {
    if (Math.abs(S.y - E.y) > 1) { const gx = colNear(E.x, S.x); mid.push({ x: gx, y: S.y }, { x: gx, y: E.y }); }
  } else if (s.kind === 'col' && e.kind === 'row') mid.push({ x: S.x, y: E.y });
  else if (s.kind === 'row' && e.kind === 'col') mid.push({ x: E.x, y: S.y });
  else if (Math.abs(S.x - E.x) > 1) { const gy = rowNear(E.y, S.y); mid.push({ x: S.x, y: gy }, { x: E.x, y: gy }); }
  return [a, S, ...mid, E, b];
}
// Trecho entre dois pontos: reta/45° se o caminho está livre, senão pelos corredores.
const LANE_STEP = 16;
const laneOf = k => ((k * 7) % 11 - 5) * LANE_STEP;
function clearRoute(a, b, skip, k) { const direct = route(a, b); return blocked(direct, skip) ? corridorPath(a, b, laneOf(k)) : direct; }
const linePath = (line, li) => roundedPath(line.stations.flatMap((id, i) => (i ? clearRoute(marker(line.stations[i - 1]), marker(id), [line.stations[i - 1], id], li * 3 + i).slice(1) : [marker(id)])));

// Capa à esquerda de todas as telas, na altura da tela mais alta (nunca no meio do diagrama).
// Capa no canto de cima à esquerda do diagrama: alinhada à esquerda com a tela mais à esquerda e no topo com a tela mais alta.
const COVER = (() => { const bs = ids.map(box); return { x: Math.min(...bs.map(b => b.x)), y: Math.min(...bs.map(b => b.y)) }; })();

// ---------- Câmera ----------
const cam = { x: 0, y: 0, k: 0.2 };
const world = $('#world');
const apply = () => { world.style.transform = 'translate(' + cam.x + 'px,' + cam.y + 'px) scale(' + cam.k + ')'; };
let applyQueued = false;
const applySoon = () => { if (applyQueued) return; applyQueued = true; requestAnimationFrame(() => { applyQueued = false; apply(); }); };
let flight = 0;
function flyTo(target, ms = 750) {
  cancelAnimationFrame(flight);
  if (reduced) { Object.assign(cam, target); apply(); return; }
  const from = { ...cam }, t0 = performance.now();
  const step = now => {
    const p = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - p, 3);
    cam.x = from.x + (target.x - from.x) * e; cam.y = from.y + (target.y - from.y) * e; cam.k = from.k + (target.k - from.k) * e;
    apply();
    if (p < 1) flight = requestAnimationFrame(step);
  };
  flight = requestAnimationFrame(step);
}
const viewFor = (b, pad = 80) => { const k = Math.min((innerWidth - pad * 2) / b.w, (innerHeight - pad * 2) / b.h, 1.4); return { k, x: innerWidth / 2 - (b.x + b.w / 2) * k, y: innerHeight / 2 - (b.y + b.h / 2) * k }; };
// Ver tudo: enquadra o diagrama na área à direita da legenda (que fica fixa à esquerda), para nada ficar atrás dela.
function viewForAll(pad = 40) {
  const b = worldBounds(), legend = $('#legend');
  const left = legend && !legend.hidden ? legend.getBoundingClientRect().right + 32 : 0;
  const k = Math.min((innerWidth - left - pad * 2) / b.w, (innerHeight - pad * 2) / b.h, 1.4);
  return { k, x: left + (innerWidth - left) / 2 - (b.x + b.w / 2) * k, y: innerHeight / 2 - (b.y + b.h / 2) * k };
}
const fitAll = () => flyTo(viewForAll());
function worldBounds() {
  const xs = [COVER.x], ys = [COVER.y], xe = [], ye = [];
  for (const id of ids) { const b = box(id); xs.push(b.x); ys.push(b.y); xe.push(b.x + W); ye.push(b.y + H + 200); }
  // títulos das jornadas, notas e capa também entram (o título da Abertura fica à esquerda da primeira tela)
  for (const el of document.querySelectorAll('#texts .sec, #texts .cover, #overlays .callout')) {
    const r = el.getBoundingClientRect(); if (!r.width) continue;
    xs.push((r.left - cam.x) / cam.k); ys.push((r.top - cam.y) / cam.k); xe.push((r.right - cam.x) / cam.k); ye.push((r.bottom - cam.y) / cam.k);
  }
  const x = Math.min(...xs), y = Math.min(...ys);
  return { x, y, w: Math.max(...xe) - x + 200, h: Math.max(...ye) - y };
}

// ---------- Cena estática ----------
function buildRails() {
  const svg = $('#rails');
  for (const line of LINES) {
    const d = linePath(line, LINES.indexOf(line));
    const g = svgEl('g', { 'data-line': line.id });
    g.append(svgEl('path', { d, class: 'rail', stroke: line.color, 'data-line': line.id }), svgEl('path', { d, class: 'pulse', stroke: '#fff' }), svgEl('path', { d, class: 'rail-hit' }));
    g.addEventListener('pointerenter', () => highlight(line));
    g.addEventListener('pointerleave', () => highlight(null));
    svg.append(g);
  }
  ids.forEach((id, n) => {
    const m = marker(id), lines = linesOf(id);
    const g = svgEl('g', { class: 'station', 'data-screen': id });
    // Tela comum: formato-assinatura do app, cheio na cor da jornada. Sem número (a ordem do arquivo não significa nada).
    // Tela em várias jornadas: OUTRO formato (círculo) escuro com anel branco grosso — como a baldeação
    // do metrô. Formato diferente é o que se distingue de relance em tamanho pequeno (só preenchimento não bastou).
    if (lines.length > 1) g.append(svgEl('circle', { cx: m.x, cy: m.y, r: 20, fill: 'var(--bg)', stroke: INTERCHANGE, 'stroke-width': 7 }));
    else { const c = lines[0]?.color || ERROR; g.append(markerShape(m.x, m.y, 17, { fill: c, stroke: c })); }
    svg.append(g);
  });
}
function buildTexts() {
  const root = $('#texts');
  ids.forEach((id, n) => {
    const m = marker(id), l = html('div', 'st-label');
    l.dataset.screen = id;
    Object.assign(l.style, { left: m.x - W / 2 + 'px', top: m.y + 42 + 'px', width: W + 'px' });
    l.append(html('div', 'st-name', SCREENS[id].name), html('div', 'st-meta', outgoing(id) + (outgoing(id) === 1 ? ' saída' : ' saídas')));
    root.append(l);
  });
  // Capa com números tirados da própria configuração (vem antes: os títulos desviam dela).
  const cover = buildCover();
  root.append(cover);
  // Títulos das jornadas: posição automática ao redor das telas da jornada, sempre à mesma distância (HEADER_GAP)
  // e sem encostar em tela, rótulo, capa ou outro título. line.header [col, linha] força uma posição, se precisar.
  const taken = ids.map(id => { const b = box(id); return { x: b.x, y: b.y, w: W, h: H + MARKER_GAP + 160 }; });
  taken.push(rectOf(cover));
  LINES.forEach((line, i) => {
    const s = html('div', 'sec');
    const num = html('div', 'sec-num', String(i + 1).padStart(2, '0'));
    const title = html('h2', 'sec-title', line.name);
    title.style.color = line.color;
    const exits = line.stations.reduce((sum, id) => sum + outgoing(id), 0);
    s.append(num, title, html('p', 'sec-goal', line.goal), html('div', 'mono', 'Jornada ' + String(i + 1).padStart(2, '0') + ' · ' + line.stations.length + ' telas · ' + exits + ' saídas'));
    root.append(s);
    const size = { w: s.offsetWidth, h: s.offsetHeight };
    const spot = line.header ? { x: line.header[0] * COL, y: line.header[1] * ROW } : headerSpot(line, size, taken);
    Object.assign(s.style, { left: spot.x + 'px', top: spot.y + 'px' });
    taken.push({ x: spot.x - 30, y: spot.y - 180, w: size.w + 30, h: size.h + 180 });
  });
}
function buildCover() {
  const cover = html('div', 'cover');
  Object.assign(cover.style, { left: COVER.x + 'px', top: COVER.y + 'px' });
  const title = html('div', 'cover-title');
  if (APP.logo) title.insertAdjacentHTML('beforeend', '<span class="cover-logo" aria-hidden="true">' + APP.logo + '</span>'); // SVG do próprio logo (constante local)
  title.append(html('h1', '', APP.name));
  cover.append(html('div', 'mono', APP.kicker ?? 'Mapa do produto · ao vivo'), title, html('p', '', APP.tagline ?? 'Cada tela abaixo é a aplicação rodando de verdade.'));
  const bento = html('div', 'bento');
  [[ids.length, 'telas'], [LINES.length, 'jornadas'], [tapsBetween(APP.keyPath.from, APP.keyPath.to), APP.keyPath.label], [EDGES.filter(e => e[5] === 'erro').length, 'caminho de erro']]
    .forEach(([n, label]) => { const d = html('div'); d.innerHTML = '<b>' + n + '</b><span>' + label + '</span>'; bento.append(d); });
  cover.append(bento);
  return cover;
}
const rectOf = el => ({ x: parseFloat(el.style.left), y: parseFloat(el.style.top), w: el.offsetWidth, h: el.offsetHeight });
const HEADER_GAP = 160;
const overlaps = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
// Título na ponta da fileira principal da jornada (onde não passam conexões), centralizado na altura das telas,
// sempre a HEADER_GAP da tela da ponta. Prefere o lado em que a jornada termina.
function headerSpot(line, size, taken) {
  const own = line.stations.filter(id => linesOf(id).length === 1);
  const pool = own.length ? own : line.stations;
  const rows = pool.map(id => SCREENS[id].pos[1]);
  const row = rows.sort((a, b) => rows.filter(r => r === b).length - rows.filter(r => r === a).length)[0];
  const inRow = ids.filter(id => SCREENS[id].pos[1] === row).map(id => SCREENS[id].pos[0]);
  const ownCols = pool.filter(id => SCREENS[id].pos[1] === row).map(id => SCREENS[id].pos[0]);
  const y = row * ROW + H / 2 - size.h / 2;
  const right = { x: Math.max(...inRow) * COL + W + HEADER_GAP, y };
  const left = { x: Math.min(...inRow) * COL - HEADER_GAP - size.w, y };
  const endsRight = Math.max(...ownCols) === Math.max(...inRow);
  const area = c => ({ x: c.x - 30, y: c.y - 180, w: size.w + 30, h: size.h + 180 }); // inclui o número vazado
  const free = c => !taken.some(t => overlaps(area(c), t));
  return [endsRight ? right : left, endsRight ? left : right].find(free) ?? (endsRight ? right : left);
}
function tapsBetween(from, to) {
  const seen = new Map([[from, 0]]), queue = [from];
  while (queue.length) { const id = queue.shift(); for (const e of EDGES) if (e[0] === id && !seen.has(e[2])) { seen.set(e[2], seen.get(id) + 1); queue.push(e[2]); } }
  return seen.get(to) ?? '–';
}

// ---------- Telas: foto + revezamento + foco ao vivo ----------
// Cada cópia da aplicação abre contextos WebGL e o navegador só aguenta ~16 ao mesmo tempo (apaga os mais antigos).
// Por isso só poucas cópias ficam abertas: cada tela mostra uma FOTO tirada dentro da própria cópia; um revezador
// abre uma tela por vez, espera o setup terminar (window.__mapaReady), refaz a foto e fecha a cópia. A tela em foco
// (clicada, tour, pílula) fica ao vivo enquanto está em foco. Telas com keepLive ficam sempre ao vivo.
const REFRESH_SLOTS = APP.refreshSlots ?? 3;     // 3 cópias × 3 contextos WebGL + a tela sob o mouse ficam abaixo do limite de 16     // cópias abertas ao mesmo tempo pelo revezador
const REFRESH_PAUSE_MS = APP.refreshPauseMs ?? 1500;
const READY_TIMEOUT_MS = 70000;
const SETTLE_MS = 600;
const HOVER_LIVE_MS = 250;                      // mouse parado em cima por esse tempo abre a tela ao vivo                          // espera um quadro estável antes da foto
const frames = {};                              // cópias abertas agora: id -> iframe
const readyOf = {};                             // id -> Promise da cópia pronta
const rectCache = {};                           // posição dos elementos da última vez que a tela esteve aberta
const snapImg = {};
let focused = null;
const sleep = ms => new Promise(r => setTimeout(r, ms));

// Foto da tela: junta os canvas visíveis da cópia (WebGL + 2D) na ordem de empilhamento, respeitando espelhamento.
// Foto: canvas visíveis (WebGL + 2D) na ordem de empilhamento + janelas HTML por cima (clonadas com os estilos
// calculados e desenhadas via SVG foreignObject), para o menu do Esc e avisos HTML também saírem na foto.
const SNAP_JS = "(async()=>{const W=innerWidth,H=innerHeight,c=document.createElement('canvas');c.width=W;c.height=H;const g=c.getContext('2d');g.fillStyle='#000';g.fillRect(0,0,W,H);\ntry{window.__mapaBeforeSnap&&__mapaBeforeSnap()}catch(e){}\nconst shown=el=>{for(let p=el;p;p=p.parentElement){const s=getComputedStyle(p);if(p.hidden||s.display==='none'||s.visibility==='hidden'||+s.opacity===0)return false}const r=el.getBoundingClientRect();return r.width>1&&r.height>1};\nconst z=el=>{let v=0;for(let p=el;p&&p!==document.body;p=p.parentElement){const n=parseInt(getComputedStyle(p).zIndex);if(!isNaN(n))v=n}return v};\nfor(const el of [...document.querySelectorAll('canvas')].filter(shown).sort((a,b)=>z(a)-z(b)))g.drawImage(el,el.getBoundingClientRect().left,el.getBoundingClientRect().top,el.getBoundingClientRect().width,el.getBoundingClientRect().height);\n// janelas HTML por cima (sem canvas dentro): clona com estilos calculados e desenha via SVG foreignObject\nconst overlays=[...document.body.querySelectorAll('div,section')].filter(el=>{const s=getComputedStyle(el);return (s.position==='absolute'||s.position==='fixed')&&+s.zIndex>0&&shown(el)&&!el.querySelector('canvas')&&!el.dataset.mapa&&el.getBoundingClientRect().width>100});\nconst top=overlays.filter(el=>!overlays.some(o=>o!==el&&o.contains(el)));\nconst inline=(src,dst)=>{const s=getComputedStyle(src);let css='';for(const p of s)css+=p+':'+s.getPropertyValue(p)+';';dst.setAttribute('style',css);const a=src.children,b=dst.children;for(let i=0;i<a.length;i++)inline(a[i],b[i])};\nfor(const el of top){const r=el.getBoundingClientRect();const clone=el.cloneNode(true);inline(el,clone);clone.style.position='static';clone.querySelectorAll('*').forEach(n=>{if(/auto|scroll/.test(n.style.overflow))n.style.overflow='hidden'});clone.style.overflow='hidden';clone.style.margin='0';clone.setAttribute('xmlns','http://www.w3.org/1999/xhtml');\nconst svg='<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"'+r.width+'\" height=\"'+r.height+'\"><foreignObject width=\"100%\" height=\"100%\">'+new XMLSerializer().serializeToString(clone)+'</foreignObject></svg>';\nconst img=new Image();img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);await img.decode();g.drawImage(img,r.left,r.top)}\nreturn c.toDataURL('image/jpeg',.86)})()";

// Fotos guardadas entre visitas (IndexedDB próprio do mapa, não toca nos dados do jogo).
const SNAP_DB = 'mapa-fotos';
const snapDb = new Promise(resolve => {
  try {
    const req = indexedDB.open(SNAP_DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore('fotos');
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(null);
  } catch { resolve(null); }
});
async function saveSnap(id, url) {
  const db = await snapDb; if (!db) return;
  try { db.transaction('fotos', 'readwrite').objectStore('fotos').put({ url, setup: SCREENS[id].setup }, id); } catch {}
}
// Devolve as telas sem foto válida guardada (essas entram no revezador).
async function loadSavedSnaps() {
  const db = await snapDb; if (!db) return ids.slice();
  const missing = await Promise.all(ids.map(id => new Promise(resolve => {
    try {
      const req = db.transaction('fotos').objectStore('fotos').get(id);
      // Foto guardada é sempre usada (refazer é manual, no botão ⟳). Só tela sem foto nenhuma entra no revezador.
      req.onsuccess = () => { const v = req.result; if (v?.url) { snapImg[id].src = v.url; resolve(null); } else resolve(id); };
      req.onerror = () => resolve(id);
    } catch { resolve(id); }
  })));
  return missing.filter(Boolean);
}

function buildScreens() {
  APP.beforeLoad?.(); // ex.: marcar o onboarding como visto, para as telas abrirem direto no app.
  ids.forEach((id, i) => {
    const b = box(id), el = html('div', 'screen is-loading');
    el.dataset.screen = id;
    Object.assign(el.style, { left: b.x + 'px', top: b.y + 'px', width: W + 'px', height: H + 'px' });
    el.style.setProperty('--glow', colorOf(id));
    el.style.setProperty('--z', (i % 4) * 60 + 'px');
    const img = html('img', 'snap');
    img.alt = '';
    img.addEventListener('load', () => el.classList.remove('is-loading'));
    snapImg[id] = img;
    el.append(img, html('div', 'shield'));
    let hoverTimer = 0;
    el.addEventListener('pointerenter', e => { if (e.buttons) return; clearTimeout(hoverTimer); hoverTimer = setTimeout(() => focusScreen(id), HOVER_LIVE_MS); });
    el.addEventListener('pointerleave', () => { clearTimeout(hoverTimer); if (focused === id && live !== id) focusScreen(live); });
    $('#screens').append(el);
  });
  loadSavedSnaps().then(missing => { missing.forEach(id => pending.add(id)); updateRefreshButton(); });
  ids.filter(id => SCREENS[id].keepLive).forEach(id => openFrame(id));
  for (let slot = 0; slot < REFRESH_SLOTS; slot++) refreshWorker(slot);
  buildRefreshButton();
}

// As cópias são vitrine: nunca tocam som. AudioContext.resume vira no-op (a aplicação tenta retomar no primeiro toque),
// áudio/vídeo HTML fica mudo, e o gancho window.__mapaMute (definido no setup) suspende o que a aplicação já criou.
function silenceWindow(win) {
  if (win.__mapaSilenced) return;
  win.__mapaSilenced = true;
  for (const name of ['AudioContext', 'webkitAudioContext']) {
    const AC = win[name];
    if (!AC) continue;
    AC.prototype.resume = function () { return Promise.resolve(); };
    // todo AudioContext criado na cópia nasce suspenso e fica assim
    const Original = AC;
    win[name] = function (...args) { const ctx = new Original(...args); try { ctx.suspend(); } catch {} return ctx; };
    win[name].prototype = Original.prototype;
  }
  const media = win.HTMLMediaElement?.prototype;
  if (media) { media.play = function () { this.muted = true; return Promise.resolve(); }; }
}
function muteFrame(win) {
  try {
    silenceWindow(win);
    const stopAll = () => {
      try { win.__mapaMute?.(); } catch {} // gancho da aplicação (o setup define): ex.: suspender o AudioContext dela
      try { for (const m of win.document.querySelectorAll('audio, video')) { m.muted = true; m.pause?.(); } } catch {}
    };
    stopAll();
    win.setInterval(stopAll, 1000);
  } catch {}
}

// Abre a cópia da tela e resolve quando o setup terminou (ou no tempo-limite).
function openFrame(id) {
  if (readyOf[id]) return readyOf[id];
  const el = document.querySelector('.screen[data-screen="' + id + '"]');
  const frame = document.createElement('iframe');
  frame.src = APP.url ? APP.url(id) : '/?mapa=' + id;
  frame.title = SCREENS[id].name;
  frame.inert = true;
  frame.className = 'is-warming';
  // Sem som: a cópia não tem permissão de tocar sozinha, e o áudio é desligado assim que o documento dela existe
  // (antes dos scripts da aplicação rodarem), não só no 'load'.
  frame.allow = "autoplay 'none'";
  const silenceEarly = setInterval(() => {
    try {
      const w = frame.contentWindow;
      if (!w || w.location.href === 'about:blank' || w.__mapaSilenced) return;
      silenceWindow(w);
      clearInterval(silenceEarly);
    } catch { clearInterval(silenceEarly); }
  }, 0);
  setTimeout(() => clearInterval(silenceEarly), 15000);
  Object.assign(frame.style, { width: W + 'px', height: H + 'px' });
  frames[id] = frame;
  readyOf[id] = new Promise(resolve => {
    frame.addEventListener('load', async () => {
      const win = frame.contentWindow;
      // Com backend ligado as telas usariam a sessão real e gravariam dados: o mapa só roda na demonstração.
      if (APP.isUnsafe?.(win)) { document.body.dataset.blocked = '1'; frame.remove(); resolve(false); return; }
      try {
        muteFrame(win);
        APP.afterLoad?.(win, id);
        // eval (e não função): o setup pode precisar de variáveis 'const' globais da aplicação, que não ficam em window.
        if (SCREENS[id].setup) win.eval(SCREENS[id].setup); else win.__mapaReady = true;
      } catch (error) { console.warn('[mapa] ' + id, error); }
      // Se o navegador derrubar o WebGL desta cópia, ela some e volta a foto (nunca fica preta na tela).
      try {
        win.document.addEventListener('webglcontextlost', () => {
          console.warn('[mapa] WebGL perdido em ' + id + ': volta a foto');
          frame.classList.add('is-warming');
          if (!SCREENS[id].keepLive) setTimeout(() => closeFrame(id), 0);
        }, true);
      } catch {}
      const t0 = performance.now();
      while (frames[id] === frame && !win.__mapaReady && performance.now() - t0 < READY_TIMEOUT_MS) await sleep(300);
      await sleep(SETTLE_MS);
      frame.classList.remove('is-warming');
      if (SCREENS[id].keepLive) el.classList.remove('is-loading');
      scheduleRefresh(100);
      resolve(frames[id] === frame);
    }, { once: true });
  });
  el.insertBefore(frame, el.querySelector('.shield'));
  return readyOf[id];
}
function cacheRects(id) {
  for (const [from, selector] of [...EDGES, ...CALLOUTS]) if (from === id) {
    const r = liveRect(id, selector);
    if (r) rectCache[id + '|' + selector] = r;
  }
}
// Nunca trocar uma foto boa por uma preta: se a nova está quase toda escura (WebGL ainda não desenhou ou perdeu o
// contexto), mantém a anterior e tenta de novo na próxima volta do revezador.
const DARK_LIMIT = 0.92;
function isMostlyBlack(url) {
  return new Promise(resolve => {
    const probe = new Image();
    probe.onload = () => {
      const c = document.createElement('canvas'); c.width = 64; c.height = 45;
      const g = c.getContext('2d'); g.drawImage(probe, 0, 0, 64, 45);
      const px = g.getImageData(0, 0, 64, 45).data; let dark = 0;
      for (let i = 0; i < px.length; i += 4) if (px[i] + px[i + 1] + px[i + 2] < 30) dark++;
      resolve(dark / (px.length / 4) > DARK_LIMIT);
    };
    probe.onerror = () => resolve(true);
    probe.src = url;
  });
}
async function takeSnap(id) {
  try {
    const url = await frames[id].contentWindow.eval(SNAP_JS);
    if (await isMostlyBlack(url)) { console.info('[mapa] foto escura descartada: ' + id); return false; }
    snapImg[id].src = url;
    saveSnap(id, url);
    return true;
  } catch (error) { console.warn('[mapa] foto ' + id, error); return false; }
}
function closeFrame(id) {
  if (!frames[id] || SCREENS[id].keepLive) return;
  cacheRects(id);
  frames[id].src = 'about:blank'; // libera os contextos WebGL já
  frames[id].remove();
  delete frames[id]; delete readyOf[id];
}
// Revezador sob demanda: só tira foto das telas que ainda não têm nenhuma (primeira visita/tela nova) ou quando se
// aperta ⟳. Nunca refaz fotos sozinho.
// Fora isso fica parado: o mapa mostra as fotos guardadas e só abre o jogo ao vivo na tela sob o mouse.
const pending = new Set();
const refreshable = ids.filter(id => !SCREENS[id].keepLive).sort((a, b) => (SCREENS[a].slow ? 1 : 0) - (SCREENS[b].slow ? 1 : 0) || (SCREENS[a].setup?.length ?? 0) - (SCREENS[b].setup?.length ?? 0));
const busy = new Set();
async function refreshWorker() {
  for (;;) {
    const id = refreshable.find(x => pending.has(x) && !busy.has(x) && x !== focused);
    if (document.hidden || !id) { updateRefreshButton(); await sleep(700); continue; }
    pending.delete(id); busy.add(id); updateRefreshButton();
    const ok = await openFrame(id);
    if (ok && frames[id]) {
      // até 3 tentativas com folga entre elas: melhor foto atrasada do que preta
      for (let attempt = 0; attempt < 3 && frames[id] && !(await takeSnap(id)); attempt++) await sleep(1500);
      cacheRects(id);
    }
    if (focused !== id) closeFrame(id);
    busy.delete(id); updateRefreshButton();
    await sleep(REFRESH_PAUSE_MS);
  }
}
function updateRefreshButton() {
  const btn = $('#refresh'); if (!btn) return;
  const left = pending.size + busy.size;
  btn.textContent = left ? '⟳ Atualizando fotos… ' + left : '⟳ Atualizar fotos';
  btn.disabled = left > 0;
}
function buildRefreshButton() {
  const btn = html('button', '', '⟳ Atualizar fotos');
  btn.id = 'refresh'; btn.type = 'button'; btn.title = 'Refaz a foto de todas as telas a partir do jogo atual';
  btn.addEventListener('click', () => { refreshable.forEach(id => pending.add(id)); updateRefreshButton(); });
  document.body.append(btn);
}
// Foco: a tela olhada fica ao vivo; a anterior volta a ser foto.
async function focusScreen(id) {
  if (focused === id) return;
  const previous = focused;
  focused = id;
  if (previous && frames[previous] && !busy.has(previous)) { await takeSnap(previous); closeFrame(previous); }
  if (id) { busy.add(id); await openFrame(id); busy.delete(id); }
}

// Posição atual (no mundo) de um elemento dentro de uma tela; se a tela está em foto, a última posição conhecida.
function liveRect(id, selector) {
  try {
    const el = frames[id]?.contentDocument?.querySelector(selector);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    // Recorta pelo tamanho da tela; fora dela, não há o que ligar.
    const left = Math.max(0, r.left), top = Math.max(0, r.top), right = Math.min(W, r.right), bottom = Math.min(H, r.bottom);
    if (right <= left || bottom <= top) return null;
    const b = box(id);
    return { x: b.x + left, y: b.y + top, w: right - left, h: bottom - top };
  } catch { return null; }
}
// Sem a cópia aberta, a posição vem das áreas declaradas no setup da tela (const SPOTS = {...}), em pixels da tela.
const declaredSpots = {};
function declaredRect(id, selector) {
  declaredSpots[id] ??= (() => { try { return JSON.parse(/const SPOTS = (\{.*?\});/.exec(SCREENS[id].setup ?? '')?.[1] ?? '{}'); } catch { return {}; } })();
  const name = /data-mapa="([^"]+)"/.exec(selector)?.[1], s = name && declaredSpots[id][name];
  if (!s) return null;
  const b = box(id), k = W / 640;
  return { x: b.x + s[0] * k, y: b.y + s[1] * k, w: (s[2] - s[0]) * k, h: (s[3] - s[1]) * k };
}
const rectIn = (id, selector) => liveRect(id, selector) ?? rectCache[id + '|' + selector] ?? declaredRect(id, selector);
// Ponto de chegada: no meio do lado da tela de destino virado para a origem (nunca no cantinho),
// chegando perpendicular. Várias chegadas no mesmo lado se espalham pelo terço do meio.
const APPROACH = 46;
function entrySide(fromId, to) {
  const f = box(fromId), t = box(to);
  if (f.y !== t.y) return f.y < t.y ? 'top' : 'bottom'; // outra fileira: entra por cima/baixo (caminho mais curto)
  return f.x < t.x ? 'left' : 'right';                  // mesma fileira: pela lateral virada para a origem
}
function entryPoint(id, side, slot = 0, slots = 1) {
  const b = box(id), cx = b.x + W / 2, cy = b.y + H / 2;
  const spread = k => (slots > 1 ? (slot / (slots - 1) - 0.5) * k : 0);
  if (side === 'top') { const x = cx + spread(W / 3); return { x, y: b.y, pre: { x, y: b.y - APPROACH } }; }
  // Por baixo: fora do centro (ali ficam o marcador e o nome); o nome da tela fica por cima da linha.
  if (side === 'bottom') { const x = cx + W / 4 + spread(W / 6); return { x, y: b.y + H, pre: { x, y: b.y + H + APPROACH } }; }
  const x = side === 'left' ? b.x : b.x + W, y = cy + spread(H / 3);
  return { x, y, pre: { x: side === 'left' ? x - APPROACH : x + APPROACH, y } };
}

// Saída: do botão até a borda lateral da própria tela, do lado do destino (trecho curto por cima da tela).
// Só sai por cima/baixo quando o destino está na mesma coluna.
function exitPoint(id, start, to) {
  const b = box(id), t = box(to), dx = t.x - b.x, dy = t.y - b.y;
  // Destino noutra fileira e o item já está na metade da tela virada para ele (ex.: barra de abas embaixo, destino abaixo):
  // sai por essa borda, com um trecho curto, em vez de dar a volta pela lateral.
  const lowerHalf = start.y > b.y + H / 2;
  if (dy > 0 && lowerHalf) return { x: start.x, y: b.y + H, side: 'bottom' };
  if (dy < 0 && !lowerHalf) return { x: start.x, y: b.y, side: 'top' };
  if (dx === 0) return { x: start.x, y: dy > 0 ? b.y + H : b.y, side: dy > 0 ? 'bottom' : 'top' };
  return { x: dx > 0 ? b.x + W : b.x, y: start.y, side: dx > 0 ? 'right' : 'left' };
}
const GAP_OUT = 30; // a conexão se afasta da borda antes de virar (não corre colada na tela)
const outward = p => ({ x: p.x + (p.side === 'right' ? GAP_OUT : p.side === 'left' ? -GAP_OUT : 0), y: p.y + (p.side === 'bottom' ? GAP_OUT : p.side === 'top' ? -GAP_OUT : 0) });
const CALLOUT_W = 220;
const PILL_MAX_W = COL - W - GAP_OUT - 20; // nunca mais larga que o vão entre telas

// Redesenha só quando algum elemento mudou de lugar (evita reiniciar as animações à toa).
let lastLayout = '', refreshTimer = 0;
const scheduleRefresh = (ms = 0) => { clearTimeout(refreshTimer); refreshTimer = setTimeout(refreshLive, ms); };
function refreshLive() {
  if (document.hidden) return;
  const layout = JSON.stringify([...EDGES, ...CALLOUTS].map(([id, selector]) => rectIn(id, selector)));
  if (layout === lastLayout) return;
  lastLayout = layout;
  const svg = $('#links'), stubs = $('#stubs'), over = $('#overlays');
  svg.replaceChildren(); stubs.replaceChildren(); over.replaceChildren();
  const defs = svgEl('defs', {});
  svg.append(defs);
  const pills = []; // posições das pílulas, para os callouts desviarem delas
  // Quantas conexões chegam em cada tela (para espalhar as chegadas no meio do lado).
  const sideOf = EDGES.map(([from, , to]) => to + ':' + entrySide(from, to)); // espalha as chegadas por lado
  const arrivals = {}, arrivalIndex = sideOf.map(k => (arrivals[k] = (arrivals[k] ?? -1) + 1));
  EDGES.forEach(([from, selector, to, label, ico, kind = ''], i) => {
    const r = rectIn(from, selector);
    if (!r) return;
    const start = { x: r.x + r.w / 2, y: r.y + r.h / 2 }, exit = exitPoint(from, start, to), out = outward(exit);
    const end = entryPoint(to, entrySide(from, to), arrivalIndex[i], arrivals[sideOf[i]] + 1);
    const c1 = kind === 'erro' ? ERROR : colorOf(from), c2 = kind === 'erro' ? ERROR : colorOf(to);
    const grad = svgEl('linearGradient', { id: 'g' + i, gradientUnits: 'userSpaceOnUse', x1: out.x, y1: out.y, x2: end.x, y2: end.y });
    grad.append(svgEl('stop', { offset: 0, 'stop-color': c1 }), svgEl('stop', { offset: 1, 'stop-color': c2 }));
    defs.append(grad);
    // Saída por cima/baixo: primeiro desce/sobe reto até o corredor entre as fileiras (sem correr por cima do nome
    // da própria tela), e só então segue para o destino.
    let first = out;
    if (exit.side === 'bottom') first = { x: out.x, y: rowGutter(rowOf(box(from).y)) + Math.abs(laneOf(i + 40)) };
    if (exit.side === 'top') first = { x: out.x, y: rowGutter(rowOf(box(from).y) - 1) - Math.abs(laneOf(i + 40)) };
    const pts = first === out ? [out, ...clearRoute(out, end.pre, [from, to], i + 40).slice(1), end]
      : [out, first, ...clearRoute(first, end.pre, [from, to], i + 40).slice(1), end];
    const d = roundedPath(pts);
    const path = svgEl('path', { d, class: 'link ' + kind, stroke: 'url(#g' + i + ')', 'data-from': from, 'data-to': to, 'data-edge': i });
    const hit = svgEl('path', { d, class: 'link-hit', 'data-edge': i, 'data-to': to }); // área de hover generosa na linha
    // Pulso de luz correndo no sentido da conexão (como nos trilhos).
    const flow = svgEl('path', { d, class: 'link-flow ' + kind, 'data-from': from, 'data-to': to, 'data-edge': i });
    svg.append(path, flow, hit);
    stubs.append(svgEl('path', { d: 'M' + start.x + ' ' + start.y + ' L' + out.x + ' ' + out.y, class: 'link ' + kind, stroke: c1, 'data-from': from, 'data-to': to, 'data-edge': i }));
    const pill = html('div', 'pill ' + kind);
    pill.dataset.from = from; pill.dataset.to = to; pill.dataset.edge = i;
    // A pílula fica no vão: ao lado da saída (laterais) ou ao lado da linha, no meio do vão entre linhas (cima/baixo).
    // A pílula cabe no vão: largura limitada (quebra em 2 linhas se precisar) e medida de verdade.
    // Largura limitada pelo CSS (max-width = vão); pílula da esquerda fica presa pela ponta direita.
    over.append(pill);
    const pw = pill.offsetWidth, ph = pill.offsetHeight, b = box(from);
    let px = exit.side === 'left' ? out.x : exit.side === 'right' ? out.x : out.x + 12;
    // Várias saídas pela mesma borda de cima/baixo (ex.: barra de abas): cada pílula numa altura, em escada.
    const sameEdge = EDGES.slice(0, i).filter(([f, s, t]) => f === from && exitPoint(f, (() => { const q = rectIn(f, s); return q ? { x: q.x + q.w / 2, y: q.y + q.h / 2 } : start; })(), t).side === exit.side).length;
    let py = exit.side === 'bottom' ? b.y + H + LABEL_BAND + 10 + sameEdge * (ph + 12) : exit.side === 'top' ? b.y - 150 - sameEdge * (ph + 12) : out.y - ph / 2;
    // Várias saídas na mesma altura (ex.: barra de navegação): empilha as pílulas em vez de sobrepor.
    const left0 = () => (exit.side === 'left' ? px - pw : px);
    const collides = () => pills.some(p => Math.abs(p.x - (left0() + pw / 2)) < (p.w + pw) / 2 && Math.abs(p.y - (py + ph / 2)) < (p.h + ph) / 2 + 6);
    const step = (out.y > b.y + H / 2 ? -1 : 1) * (ph + 8); // empilha rumo ao meio da tela, longe dos trilhos
    // Saída por cima/baixo: a pílula fica colada no primeiro trecho da própria linha (se a linha vira logo para o lado,
    // a pílula acompanha esse trecho em vez de ficar solta no vão).
    if (exit.side === 'top' || exit.side === 'bottom') {
      const next = pts.find((p, k) => k > 0 && (Math.abs(p.x - out.x) > 1 || Math.abs(p.y - out.y) > 1)) ?? out;
      if (Math.abs(next.x - out.x) < 1) { const lo = Math.min(out.y, next.y), hi = Math.max(out.y, next.y) - ph; py = Math.max(lo, Math.min(py, hi)); }
      else { px = (Math.abs(next.y - out.y) < 1 ? Math.min(out.x, next.x) + Math.abs(next.x - out.x) / 2 - pw / 2 : (out.x + next.x) / 2 - pw / 2); py = (out.y + next.y) / 2 + (exit.side === 'bottom' ? 10 : -10 - ph); }
    }
    for (let n = 0; collides() && n < 8; n++) py += step;
    Object.assign(pill.style, { left: px + 'px', top: py + 'px', transform: exit.side === 'left' ? 'translateX(-100%)' : 'none' });
    pill.style.setProperty('--c', c2);
    const mid = { x: (exit.side === 'left' ? px - pw : px) + pw / 2, y: py + ph / 2 };
    pill.innerHTML = icon(ico) + '<span></span>';
    pill.lastChild.textContent = label;
    const halo = html('div', 'halo');
    halo.dataset.from = from; halo.dataset.edge = i;
    halo.style.cssText = 'left:' + (r.x - 4) + 'px;top:' + (r.y - 4) + 'px;width:' + (r.w + 8) + 'px;height:' + (r.h + 8) + 'px;--c:' + c2; // cor do destino (a tela-hub tem cor neutra)
    over.append(halo);
    pills.push({ x: mid.x, y: mid.y, w: pw, h: ph });
  });
  for (const [id, selector, text] of CALLOUTS) {
    const r = rectIn(id, selector);
    if (!r) continue;
    const b = box(id), dot = { x: r.x + r.w / 2, y: r.y + r.h / 2 };
    // À direita da tela; se ali já houver uma pílula, vai para a esquerda (texto nunca sobrepõe texto).
    const CALLOUT_H = 100; // até 4 linhas, abaixo da linha-guia
    const hits = (x, top) => pills.some(p => Math.abs(p.x - (x + CALLOUT_W / 2)) < (p.w + CALLOUT_W) / 2 && Math.abs(p.y - (top + CALLOUT_H / 2)) < (p.h + CALLOUT_H) / 2);
    const rightX = b.x + W + 28, leftX = b.x - 28 - CALLOUT_W;
    const isLeft = hits(rightX, dot.y + 12) && !hits(leftX, dot.y + 12);
    const isAbove = hits(rightX, dot.y + 12) && hits(leftX, dot.y + 12); // os dois lados ocupados: texto acima da linha
    const textX = isLeft ? leftX : rightX;
    const lineX = isLeft ? textX + CALLOUT_W + 6 : dot.x, lineW = isLeft ? dot.x - lineX : textX - dot.x - 6;
    const d = html('div', 'callout-dot'); d.style.cssText = 'left:' + dot.x + 'px;top:' + dot.y + 'px';
    const l = html('div', 'callout-line'); l.style.cssText = 'left:' + lineX + 'px;top:' + dot.y + 'px;width:' + lineW + 'px';
    const t = html('div', 'callout', text); t.style.cssText = 'left:' + textX + 'px;top:' + (isAbove ? dot.y - 12 - CALLOUT_H : dot.y + 12) + 'px;text-align:' + (isLeft ? 'right' : 'left') + (isAbove ? ';display:flex;flex-direction:column;justify-content:flex-end;height:' + CALLOUT_H + 'px' : ''); // abaixo da linha-guia
    over.append(l, d, t);
  }
  if (hlLine) highlight(hlLine);
  if (hotKey !== null) { const k = hotKey; hotKey = null; hotEdge(k, EDGES[k]?.[2]); } // redesenho recria os elementos
}

// ---------- Destaque de jornada ----------
let hlLine = null;
function highlight(line) {
  hlLine = line;
  document.body.classList.toggle('hl', !!line);
  document.querySelectorAll('.on-hl').forEach(el => el.classList.remove('on-hl'));
  if (!line) return;
  const inLine = id => line.stations.includes(id);
  document.querySelectorAll('[data-screen]').forEach(el => inLine(el.dataset.screen) && el.classList.add('on-hl'));
  document.querySelectorAll('.rail[data-line="' + line.id + '"]').forEach(el => el.classList.add('on-hl'));
  document.querySelectorAll('[data-from]').forEach(el => inLine(el.dataset.from) && (!el.dataset.to || inLine(el.dataset.to)) && el.classList.add('on-hl'));
}

// ---------- Legenda ----------
function buildLegend() {
  const lg = $('#legend');
  lg.innerHTML = '<h2>Jornadas<button type="button" class="lg-min" title="Minimizar/expandir a legenda">–</button></h2>';
  const LEGEND_KEY = 'mapa.legenda.minimizada';
  const setMin = on => { lg.classList.toggle('is-min', on); lg.querySelector('.lg-min').textContent = on ? '+' : '–'; try { localStorage.setItem(LEGEND_KEY, on ? '1' : ''); } catch {} };
  lg.querySelector('.lg-min').addEventListener('click', e => { e.stopPropagation(); setMin(!lg.classList.contains('is-min')); });
  try { if (localStorage.getItem(LEGEND_KEY)) setTimeout(() => setMin(true)); } catch {}
  LINES.forEach((line, i) => {
    const row = html('div', 'ln');
    row.style.setProperty('--c', line.color);
    row.innerHTML = '<i></i><span>' + (i + 1) + ' · ' + line.name + '</span>';
    row.addEventListener('pointerenter', () => highlight(line));
    row.addEventListener('pointerleave', () => highlight(null));
    row.addEventListener('click', () => startTour(i));
    lg.append(row);
  });
  lg.insertAdjacentHTML('beforeend', '<h2 style="margin-top:14px">Símbolos</h2>'
    // Legenda desenha os dois marcadores exatamente como no mapa (mesmo formato, cor e número).
    + '<div class="sym"><svg viewBox="0 0 34 22" style="height:22px">' + markerSvg(17, 11, 9.5, { fill: (LINES.find(l => { const c = parseInt(l.color.slice(1), 16); return ((c >> 16) * .3 + ((c >> 8) & 255) * .59 + (c & 255) * .11) < 170; }) ?? LINES[0])?.color ?? 'var(--t1)' }) + '</svg>Tela</div>'
    + '<div class="sym"><svg viewBox="0 0 34 22" style="height:22px"><circle cx="17" cy="11" r="8.5" fill="var(--bg)" stroke="' + INTERCHANGE + '" stroke-width="2.6"/></svg>Tela em várias jornadas</div>'
    + '<div class="sym"><svg><path d="M0 9h34" stroke="#cfc3d8" stroke-width="1.5"/></svg>Leva a outra tela</div>'
    + '<div class="sym"><svg><path d="M0 9h34" stroke="#fff" stroke-width="2.5" stroke-dasharray="1 6" stroke-linecap="round"/></svg>Abre uma janela por cima</div>'
    + (EDGES.some(e => e[5] === 'erro') ? '<div class="sym"><svg><path d="M0 9h34" stroke="' + ERROR + '" stroke-width="2.5"/></svg>Mostra um erro</div>' : '')
    + (APP.iconLegend?.length ? '<h2 class="sub">Ícones das pílulas</h2>' + APP.iconLegend.map(([ico, text]) => '<div class="sym ico"><span class="pill-ico">' + icon(ico) + '</span>' + text + '</div>').join('') : '')
    + '<div class="keys">Arraste para mover · roda para zoom<br>Clique numa tela para aproximar<br>Clique num "toca em…" para ir até a tela · <kbd>⌫</kbd> volta<br><kbd>T</kbd> tour <kbd>←</kbd><kbd>→</kbd> passos <kbd>1</kbd>–<kbd>' + LINES.length + '</kbd> jornada<br><kbd>V</kbd> vitrine <kbd>F</kbd> ver tudo <kbd>P</kbd> pôster</div>');
}

// ---------- Tela interativa ----------
let live = null;
function setLive(id) {
  // As telas são vivas (refletem o app atual) mas não interativas: clicar só aproxima a câmera.
  document.querySelectorAll('.screen.is-live').forEach(el => el.classList.remove('is-live'));
  live = id;
  focusScreen(id);
  if (!id) return;
  document.querySelector('.screen[data-screen="' + id + '"]').classList.add('is-live');
  const b = box(id);
  flyTo(viewFor({ x: b.x - 40, y: b.y - 40, w: W + 80, h: H + 160 }));
}

// ---------- Destaque de uma conexão no hover (pílula ou linha) ----------
// Acende a linha, o botão de origem e a tela de destino; o resto esmaece.
let hotKey = null;
function hotEdge(i, to) {
  if (i === hotKey) return;
  hotKey = i;
  document.body.classList.toggle('edge-hl', i !== null);
  document.querySelectorAll('.is-hot').forEach(el => el.classList.remove('is-hot'));
  if (i === null) return;
  document.querySelectorAll('[data-edge="' + i + '"]').forEach(el => el.classList.add('is-hot'));
  document.querySelector('.screen[data-screen="' + to + '"]')?.classList.add('is-hot');
}
document.documentElement.addEventListener('pointerleave', () => hotEdge(null)); // mouse saiu da janela
document.addEventListener('pointerover', e => {
  const el = e.target.closest?.('.pill, .link-hit');
  hotEdge(el ? el.dataset.edge : null, el?.dataset.to);
});

// ---------- Ir até a tela de destino (clique na pílula) ----------
const history = [];
function goToScreen(id) {
  history.push({ ...cam });
  focusScreen(id);
  const b = box(id);
  flyTo(viewFor({ x: b.x - 120, y: b.y - 80, w: W + 240, h: H + 260 }));
  const el = document.querySelector('.screen[data-screen="' + id + '"]');
  el.classList.remove('is-target'); void el.offsetWidth; el.classList.add('is-target'); // pisca ao chegar
}
const goBack = () => { if (history.length) flyTo(history.pop()); };

// ---------- Tour ----------
const tour = { on: false, line: 0, step: 0 };
function startTour(lineIndex = tour.line) { Object.assign(tour, { on: true, line: lineIndex, step: 0 }); showStep(); }
function showStep() {
  const line = LINES[tour.line], id = line.stations[tour.step], next = line.stations[tour.step + 1];
  const edge = EDGES.find(e => e[0] === id && e[2] === next);
  const card = $('#tour');
  card.hidden = false;
  card.style.setProperty('--c', line.color);
  card.innerHTML = '<div class="step">Jornada ' + String(tour.line + 1).padStart(2, '0') + ' · ' + line.name + ' · passo ' + (tour.step + 1) + '/' + line.stations.length + '</div><h3></h3><p class="goal"></p><p><b>Ação:</b> <span class="act"></span></p>';
  card.querySelector('h3').textContent = SCREENS[id].name;
  card.querySelector('.goal').textContent = line.goal;
  card.querySelector('.act').textContent = edge ? edge[3] : next ? 'segue para ' + SCREENS[next].name : 'fim da jornada';
  highlight(line);
  focusScreen(id);
  const b = box(id);
  flyTo(viewFor({ x: b.x - 200, y: b.y - 60, w: W + 400, h: H + 220 }));
}
function stopTour() { tour.on = false; $('#tour').hidden = true; highlight(null); }

// ---------- Interação ----------
const vp = $('#viewport');
let drag = null;
vp.addEventListener('pointerdown', e => {
  drag = { x: e.clientX, y: e.clientY, cx: cam.x, cy: cam.y, moved: false, target: e.target };
  try { vp.setPointerCapture(e.pointerId); } catch {} // Soltar o mouse em cima de uma tela não deixa o arraste preso.
  cancelAnimationFrame(flight);
});
vp.addEventListener('pointercancel', () => { drag = null; vp.classList.remove('is-panning'); });
addEventListener('pointermove', e => {
  if (!drag) return;
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
  if (!drag.moved && Math.hypot(dx, dy) < 5) return;
  drag.moved = true;
  vp.classList.add('is-panning');
  cam.x = drag.cx + dx; cam.y = drag.cy + dy; applySoon();
});
addEventListener('pointerup', () => {
  if (drag && !drag.moved) {
    const pill = drag.target.closest?.('.pill');
    const shield = drag.target.closest?.('.shield');
    if (pill) goToScreen(pill.dataset.to); // pílula = atalho: voa até a tela de destino
    else setLive(shield ? shield.parentElement.dataset.screen : null);
  }
  drag = null;
  vp.classList.remove('is-panning');
});
vp.addEventListener('wheel', e => {
  e.preventDefault();
  cancelAnimationFrame(flight);
  const k = Math.min(2, Math.max(0.04, cam.k * Math.exp(-e.deltaY * 0.0015)));
  cam.x = e.clientX - (e.clientX - cam.x) * (k / cam.k);
  cam.y = e.clientY - (e.clientY - cam.y) * (k / cam.k);
  cam.k = k; applySoon();
}, { passive: false });
addEventListener('keydown', e => {
  if (e.target.closest?.('input, textarea')) return;
  const key = e.key.toLowerCase();
  if (key === 't') { tour.on ? stopTour() : startTour(); }
  else if (key === 'arrowright' && tour.on) { tour.step = Math.min(tour.step + 1, LINES[tour.line].stations.length - 1); showStep(); }
  else if (key === 'arrowleft' && tour.on) { tour.step = Math.max(tour.step - 1, 0); showStep(); }
  else if (/^[1-9]$/.test(key) && Number(key) <= LINES.length) startTour(Number(key) - 1);
  else if (key === 'v') document.body.classList.toggle('vitrine');
  else if (key === 'f') { setLive(null); fitAll(); }
  else if (key === 'p') { setLive(null); stopTour(); Object.assign(cam, viewForAll(20)); apply(); setTimeout(print, 300); }
  else if (key === 'escape') { stopTour(); setLive(null); }
  else if (key === 'backspace') { e.preventDefault(); goBack(); }
});
// Redimensionar a janela não mexe na câmera: o diagrama fica onde estava (o resto se alcança arrastando).

buildRails();
buildTexts();
buildScreens();
buildLegend();
Object.assign(cam, viewForAll());
apply();
// Verificação: lista trilhos e conexões que passam atrás de alguma tela (deve voltar vazio). Console: mapaLinhas()
// Depuração: enquadra um grupo de telas. Console: mapaVer(['mode','car'])
window.mapaVer = list => { const bs = list.map(box), x = Math.min(...bs.map(b => b.x)) - 400, y = Math.min(...bs.map(b => b.y)) - 300;
  Object.assign(cam, viewFor({ x, y, w: Math.max(...bs.map(b => b.x + W)) + 400 - x, h: Math.max(...bs.map(b => b.y + H)) + 400 - y }, 20)); apply(); };
window.mapaLinhas = () => {
  const out = [];
  const probe = (path, skip, what) => {
    const len = path.getTotalLength();
    for (let d = 0; d <= len; d += 20) {
      const p = path.getPointAtLength(d);
      const hit = ids.find(id => !skip.includes(id) && (() => { const s = box(id); return p.x > s.x && p.x < s.x + W && p.y > s.y && p.y < s.y + H; })());
      if (hit) { out.push(what + ' × ' + hit); return; }
    }
  };
  for (const p of document.querySelectorAll('#rails .rail')) { const line = LINES.find(l => l.id === p.dataset.line); probe(p, line.stations, 'trilho ' + line.id); }
  for (const p of document.querySelectorAll('#links path.link')) probe(p, [p.dataset.from, p.dataset.to], 'conexão ' + p.dataset.from + '→' + p.dataset.to);
  return out;
};
// Verificação: lista pílulas, notas e títulos que encostam em alguma tela (deve voltar vazio). Use no console: mapaCheck()
window.mapaCheck = () => {
  const screens = ids.map(id => ({ id, ...box(id), w: W, h: H }));
  const world = el => { const r = el.getBoundingClientRect(), k = cam.k; return { x: (r.left - cam.x) / k, y: (r.top - cam.y) / k, w: r.width / k, h: r.height / k }; };
  const problems = [];
  for (const el of document.querySelectorAll('.pill, .callout, .sec')) {
    const r = world(el);
    for (const s of screens) if (overlaps(r, s)) problems.push((el.className.split(' ')[0]) + ' "' + el.textContent.trim().slice(0, 40) + '" × tela ' + s.id);
  }
  return problems;
};
document.documentElement.style.setProperty('--pill-max', PILL_MAX_W + 'px');
document.fonts?.ready.then(() => { lastLayout = ''; refreshLive(); }); // fonte final muda a largura dos textos
setInterval(refreshLive, REFRESH_MS); // As telas são vivas: conexões e halos acompanham o layout atual.
