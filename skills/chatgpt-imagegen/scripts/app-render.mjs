#!/usr/bin/env node
// Renderiza no navegador logado (CDP) uma cena montada pelo PRÓPRIO código de um app e salva PNG recortado pelo elemento.
// Uso: node app-render.mjs (--serve <raiz-do-app> | --url <app já rodando, ex. dev server>) [--mount /prefixo=<pasta>]... --page index.html --js cena.js [--data dados.json] --out saida.png [--scale 2] [--width 1400 --height 1000]
// cena.js: corpo de função async, roda na página do app com window.IMAGEGEN_DATA; deve criar um elemento #imagegen-capture.
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import { connect } from '../../play-publish/scripts/cdp.mjs';

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.webp': 'image/webp', '.avif': 'image/avif', '.svg': 'image/svg+xml', '.ttf': 'font/ttf', '.woff2': 'font/woff2' };
const CAPTURE_ID = 'imagegen-capture';
const LOAD_WAIT_MS = 2500;
const print = obj => console.log(JSON.stringify(obj));
const sleep = ms => new Promise(ok => setTimeout(ok, ms));

function parseArgs(argv) {
  const args = { mounts: [], page: 'index.html', scale: 2, width: 1400, height: 1000 };
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i], next = () => argv[++i];
    if (key === '--serve') args.root = path.resolve(next());
    else if (key === '--url') args.url = next();
    else if (key === '--mount') { const [prefix, dir] = next().split('='); args.mounts.push([prefix.replace(/\/$/, ''), path.resolve(dir)]); }
    else if (key === '--page') args.page = next();
    else if (key === '--js') args.js = fs.readFileSync(next(), 'utf8');
    else if (key === '--data') args.data = JSON.parse(fs.readFileSync(next(), 'utf8'));
    else if (key === '--out') args.out = path.resolve(next());
    else if (key === '--scale') args.scale = Number(next());
    else if (key === '--width') args.width = Number(next());
    else if (key === '--height') args.height = Number(next());
    else if (key === '--transparent') args.isTransparent = true;
    else throw new Error('argumento desconhecido: ' + key);
  }
  if ((!args.root && !args.url) || args.js === undefined || !args.out) throw new Error('uso: (--serve <raiz> | --url <http://...>) --js <cena.js> --out <png> [--mount /p=<dir>] [--data json] [--page index.html] [--scale 2] [--width 1400 --height 1000] [--transparent]');
  return args;
}

// Servidor estático efêmero (porta livre), só enquanto o script roda.
function serve(root, mounts) {
  const server = http.createServer((req, res) => {
    let url;
    try { url = decodeURIComponent(req.url.split('?')[0]); } catch { res.writeHead(400); return res.end(); }
    const mount = mounts.find(([prefix]) => url.startsWith(prefix + '/'));
    const base = mount ? mount[1] : root;
    const file = path.resolve(base, '.' + (mount ? url.slice(mount[0].length) : url));
    const rel = path.relative(base, file);
    // Só serve o que está dentro da raiz/mount.
    if (rel.startsWith('..') || path.isAbsolute(rel) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream' });
    fs.createReadStream(file).on('error', () => res.destroy()).pipe(res);
  });
  return new Promise(ok => server.listen(0, '127.0.0.1', () => ok(server)));
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const server = args.url ? null : await serve(args.root, args.mounts);
  const conn = await connect();
  let targetId;
  try {
    // Aba própria (não mexe nas abas do usuário) com viewport fixo: nada é cortado pelo tamanho da janela.
    ({ result: { targetId } } = await conn.send('Target.createTarget', { url: 'about:blank' }));
    const { result: { sessionId } } = await conn.send('Target.attachToTarget', { targetId, flatten: true });
    const send = (method, params = {}) => conn.send(method, params, sessionId);
    await send('Emulation.setDeviceMetricsOverride', { width: args.width, height: args.height, deviceScaleFactor: args.scale, mobile: false });
    // --transparent: a captura sai com alpha (a cena deve deixar o #imagegen-capture sem fundo).
    if (args.isTransparent) await send('Emulation.setDefaultBackgroundColorOverride', { color: { r: 0, g: 0, b: 0, a: 0 } });
    // Aba em segundo plano congela timers e captura: simula foco e ciclo de vida ativo.
    await send('Emulation.setFocusEmulationEnabled', { enabled: true });
    await send('Page.setWebLifecycleState', { state: 'active' }).catch(() => {});
    await send('Page.enable');
    const nav = await send('Page.navigate', { url: args.url || 'http://127.0.0.1:' + server.address().port + '/' + args.page });
    if (nav.error || nav.result?.errorText) throw new Error('navegação falhou: ' + (nav.error?.message || nav.result.errorText));
    await sleep(LOAD_WAIT_MS);
    const scene = '(async () => { window.IMAGEGEN_DATA = ' + JSON.stringify(args.data ?? null) + '; await (async () => { ' + args.js + '\n})(); await document.fonts.ready;'
      // Espera as imagens da cena (img e <image> de SVG) carregarem, em vez de um tempo fixo.
      + ' const cap = document.getElementById(' + JSON.stringify(CAPTURE_ID) + ');'
      + ' if (cap) { const hrefs = [...cap.querySelectorAll("img")].map(i => i.src).concat([...cap.querySelectorAll("image")].map(i => i.getAttribute("href") || i.getAttribute("xlink:href")));'
      + ' await Promise.race([Promise.all(hrefs.filter(Boolean).map(h => new Promise(ok => { const im = new Image(); im.onload = im.onerror = ok; im.src = h; }))), new Promise(r => setTimeout(r, 15000))]); }'
      + ' await new Promise(r => setTimeout(r, 300));'
      + ' const el = document.getElementById(' + JSON.stringify(CAPTURE_ID) + '); if (!el) return { error: "a cena não criou #' + CAPTURE_ID + '" };'
      + ' const r = el.getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height }; })()';
    const evaluated = await send('Runtime.evaluate', { expression: scene, awaitPromise: true, returnByValue: true });
    const box = evaluated.result?.result?.value;
    if (!box || box.error) throw new Error(box?.error || evaluated.result?.exceptionDetails?.exception?.description || 'falha ao montar a cena');
    const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { ...box, scale: 1 } });
    fs.mkdirSync(path.dirname(args.out), { recursive: true });
    fs.writeFileSync(args.out, Buffer.from(shot.result.data, 'base64'));
    print({ file: args.out, w: Math.round(box.width * args.scale), h: Math.round(box.height * args.scale) });
  } finally {
    if (targetId) await conn.send('Target.closeTarget', { targetId }).catch(() => {});
    conn.close(); server?.close();
  }
}

main().catch(error => { print({ error: error.message }); process.exit(1); });
