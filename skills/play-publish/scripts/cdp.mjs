// Conexão CDP com o navegador já logado (nunca --headless, nunca fecha o navegador).
// Lê a porta/caminho do DevToolsActivePort do Chromium ou Chrome; CDP_WS sobrescreve.
import fs from 'node:fs';
import os from 'node:os';
const PORT_FILES = ['.config/chromium/DevToolsActivePort', '.config/google-chrome/DevToolsActivePort',
  'AppData/Local/Google/Chrome/User Data/DevToolsActivePort', 'AppData/Local/Chromium/User Data/DevToolsActivePort',
  'AppData/Local/Microsoft/Edge/User Data/DevToolsActivePort'];
// O arquivo DevToolsActivePort pode sobrar de um navegador já fechado: pergunta antes à porta padrão (9222).
async function liveWs() {
  try { const r = await fetch('http://127.0.0.1:' + (process.env.CDP_PORT || 9222) + '/json/version', { signal: AbortSignal.timeout(2000) }); return (await r.json()).webSocketDebuggerUrl; } catch { return null; }
}
function browserWs() {
  if (process.env.CDP_WS) return process.env.CDP_WS;
  for (const rel of PORT_FILES) {
    const file = os.homedir() + '/' + rel;
    if (!fs.existsSync(file)) continue;
    const [port, path] = fs.readFileSync(file, 'utf8').split('\n');
    return 'ws://127.0.0.1:' + port.trim() + path.trim();
  }
  throw new Error('navegador sem depuração remota: abra o Chromium com --remote-debugging-port=9222');
}
export async function connect() {
  // Porta pedida (CDP_PORT) fora do ar = erro: não cai para o arquivo de outro navegador.
  const live = process.env.CDP_WS || (await liveWs());
  if (!live && process.env.CDP_PORT) throw new Error('nenhum navegador com depuração na porta ' + process.env.CDP_PORT);
  const ws = new WebSocket(live || browserWs());
  await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error('CDP recusou a conexão')); });
  let id = 0; const pending = {};
  ws.onmessage = event => { const msg = JSON.parse(event.data); if (pending[msg.id]) { pending[msg.id](msg); delete pending[msg.id]; } };
  // Todo comando tem prazo: uma aba travada responderia nunca e prenderia o script.
  const send = (method, params = {}, sessionId, timeoutMs = 60000) => new Promise((ok, fail) => {
    const myId = ++id;
    const timer = setTimeout(() => { delete pending[myId]; fail(new Error('CDP sem resposta: ' + method)); }, timeoutMs);
    pending[myId] = msg => { clearTimeout(timer); ok(msg); };
    ws.send(JSON.stringify({ id: myId, method, params, sessionId }));
  });
  return { ws, send, close: () => ws.close() };
}
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
// Abre (ou reaproveita) uma aba e devolve helpers presos a ela.
export async function page(conn, url, match) {
  const { send } = conn;
  const { result: { targetInfos } } = await send('Target.getTargets');
  let target = targetInfos.find(t => t.type === 'page' && t.url.includes(match));
  if (!target) target = { targetId: (await send('Target.createTarget', { url })).result.targetId };
  let { result: { sessionId } } = await send('Target.attachToTarget', { targetId: target.targetId, flatten: true });
  // Aba em segundo plano pode estar congelada pelo navegador (JS parado): traz para a frente e descongela.
  const wake = async sid => {
    await send('Target.activateTarget', { targetId: target.targetId });
    await send('Page.bringToFront', {}, sid, 5000).catch(() => {});
    await send('Page.setWebLifecycleState', { state: 'active' }, sid, 5000).catch(() => {});
  };
  await wake(sessionId);
  // Aba reaproveitada que mesmo assim não responde (renderizador travado): fecha só ela e abre outra.
  const isAlive = await send('Runtime.evaluate', { expression: '1', returnByValue: true }, sessionId, 5000).then(r => !r.error, () => false);
  if (!isAlive) {
    await send('Target.closeTarget', { targetId: target.targetId }).catch(() => {});
    target = { targetId: (await send('Target.createTarget', { url })).result.targetId };
    ({ result: { sessionId } } = await send('Target.attachToTarget', { targetId: target.targetId, flatten: true }));
    await wake(sessionId);
  }
  await send('Target.activateTarget', { targetId: target.targetId });
  await send('Page.enable', {}, sessionId);
  // Aba em segundo plano não renderiza (o Console fica em "Carregando"): traz para a frente e simula foco.
  await send('Page.bringToFront', {}, sessionId);
  await send('Emulation.setFocusEmulationEnabled', { enabled: true }, sessionId);
  // Aba que caiu (renderizador morto) não responde mais: avisa em vez de esperar o prazo de cada comando.
  let crashed = false;
  conn.ws.addEventListener('message', event => { const msg = JSON.parse(event.data); if (msg.sessionId === sessionId && msg.method === 'Inspector.targetCrashed') crashed = true; });
  await send('Inspector.enable', {}, sessionId, 5000).catch(() => {});
  const evaluate = async expression => {
    if (crashed) throw new Error('a aba do navegador caiu (renderizador morto): recarregue a página ou reinicie o navegador');
    const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true }, sessionId, 30000)
      .catch(error => { throw crashed ? new Error('a aba do navegador caiu (renderizador morto): recarregue a página ou reinicie o navegador') : error; });
    return r.result?.result?.value;
  };
  const text = () => evaluate('document.body ? document.body.innerText : ""');
  const navigate = async to => { await send('Page.navigate', { url: to }, sessionId); await sleep(1500); };
  const waitFor = async (check, timeoutMs, everyMs = 1000) => {
    const end = Date.now() + timeoutMs;
    for (;;) { const value = await check(); if (value) return value; if (Date.now() > end) return null; await sleep(everyMs); }
  };
  // Clique real (mouse) no elemento visível cujo texto bate: formulários Angular ignoram el.click().
  const clickText = async (pattern, { inDialog = false, last = false } = {}) => {
    const rect = await evaluate(`(() => {
      const re = new RegExp(${JSON.stringify(pattern.source)}, ${JSON.stringify(pattern.flags)});
      const root = ${inDialog} ? [...document.querySelectorAll('[role=dialog], mat-dialog-container')].filter(d => d.offsetParent).pop() : document;
      if (!root) return null;
      const items = [...root.querySelectorAll('button, a, [role=button], [role=tab]')]
        .filter(el => el.offsetParent && !el.disabled && el.getAttribute('aria-disabled') !== 'true' && re.test(el.innerText.trim()));
      const el = ${last} ? items.pop() : items[0];
      if (!el) return null;
      el.scrollIntoView({ block: 'center' });
      const r = el.getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    })()`);
    if (!rect) return false;
    await sleep(300);
    for (const type of ['mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: rect.x, y: rect.y, button: 'left', clickCount: 1 }, sessionId);
    return true;
  };
  const setFile = async (selector, file) => {
    await send('DOM.enable', {}, sessionId);
    const doc = await send('DOM.getDocument', { depth: -1, pierce: true }, sessionId);
    const found = await send('DOM.querySelectorAll', { nodeId: doc.result.root.nodeId, selector }, sessionId);
    const nodeId = found.result?.nodeIds?.[0];
    if (!nodeId) return false;
    const r = await send('DOM.setFileInputFiles', { nodeId, files: [file] }, sessionId);
    return !r.error;
  };
  const screenshot = async file => {
    const s = await send('Page.captureScreenshot', { format: 'png' }, sessionId);
    fs.writeFileSync(file, Buffer.from(s.result.data, 'base64'));
    return file;
  };
  return { evaluate, text, navigate, waitFor, clickText, setFile, screenshot, sleep };
}
