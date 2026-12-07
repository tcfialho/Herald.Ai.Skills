#!/usr/bin/env node
// Gera imagem no chatgpt.com logado (ImageGen) via CDP e salva o PNG. Saída: UMA linha JSON.
// Reaproveita a conexão CDP da skill play-publish (não duplicar).
import fs from 'node:fs';
import path from 'node:path';
import { connect, page } from '../../play-publish/scripts/cdp.mjs';

const CHATGPT_URL = 'https://chatgpt.com/';
const POLL_MS = 3000;
const STABLE_POLLS = 3;
const DEFAULT_TIMEOUT_S = 300;
const GENERATED_ALT = /gerada|generated/i;
// Falhas conhecidas do chatgpt.com: param a espera na hora (sem gastar o prazo inteiro).
const RETRYABLE_ERROR = /envie sua mensagem novamente|algo deu errado|something went wrong|resend your message|account (has )?changed|sua conta mudou|network error|erro de rede/i;
const FATAL_ERROR = /atingiu o limite|limite de (gera|cria)|reached (the|your) (image )?(generation )?limit|rate limit|tente novamente (mais tarde|em)|try again (later|in)|\bviola(r|ria|ção|cao|tes?)?\b|content polic|não posso (criar|gerar)|can.t (create|generate)/i;
const MAX_ATTEMPTS = 2;
const IMAGE_INPUT = 'input[type=file][accept="image/*"][multiple]';

function parseArgs(argv) {
  const args = { refs: [], timeout: DEFAULT_TIMEOUT_S };
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i], next = () => argv[++i];
    if (key === '--prompt') args.prompt = next();
    else if (key === '--prompt-file') args.prompt = fs.readFileSync(next(), 'utf8').trim();
    else if (key === '--ref') args.refs.push(path.resolve(next()));
    else if (key === '--out') args.out = path.resolve(next());
    else if (key === '--continue') args.isContinue = true;
    else if (key === '--chat') args.chat = next();
    else if (key === '--timeout') args.timeout = Number(next());
    else if (key === '--status') args.isStatus = true;
    else throw new Error('argumento desconhecido: ' + key);
  }
  if (!args.isStatus && (!args.prompt || !args.out)) throw new Error('uso: --prompt|--prompt-file <txt> --out <arquivo.png> [--ref img]... [--continue|--chat <url>] [--timeout s] | --status');
  for (const ref of args.refs) if (!fs.existsSync(ref)) throw new Error('referência não existe: ' + ref);
  // Upload de vários arquivos em sequência não é garantido no composer: junte as referências numa folha (imgtool contact).
  if (args.refs.length > 1) throw new Error('use 1 --ref; para várias referências junte numa folha: imgtool.py contact a.png b.png --out ref.png');
  return args;
}

const print = obj => console.log(JSON.stringify(obj));
const CLEAN_PAGE_TIMEOUT_MS = 20000;
// Imagens geradas na página: src + se já carregou. Identidade por src (não por posição): imagem que já existia nunca conta como nova.
const GENERATED_IMAGES = `[...document.querySelectorAll('main img')].filter(i => ${GENERATED_ALT}.test(i.alt)).map(i => ({ src: i.src, isLoaded: i.complete && i.naturalWidth > 0, w: i.naturalWidth, h: i.naturalHeight }))`;
const IS_LOGGED_IN = "!!document.querySelector('.ProseMirror') && !document.querySelector('[data-testid=login-button]')";
const TAIL_TEXT = "(document.querySelector('main')?.innerText || '').replace(/\\s+/g, ' ').slice(-3000)";
const SEND_BUTTON = "[...document.querySelectorAll('button')].find(b => /^(Enviar|Send)/.test(b.getAttribute('aria-label') || '') || b.dataset.testid === 'send-button')";

// Chat novo: só segue quando a página antiga sumiu (URL na raiz e nenhuma imagem gerada na tela).
// Sem isso, a imagem da conversa anterior ainda visível era devolvida como resultado.
async function openChat(p, args) {
  if (args.isContinue) return;
  await p.navigate(args.chat || CHATGPT_URL);
  if (args.chat) return;
  const isClean = await p.waitFor(() => p.evaluate(`location.pathname === '/' && ${GENERATED_IMAGES}.length === 0 && !!document.querySelector('.ProseMirror')`), CLEAN_PAGE_TIMEOUT_MS, 500);
  if (!isClean) throw new Error('chat novo não carregou limpo em ' + CLEAN_PAGE_TIMEOUT_MS / 1000 + ' s');
}

async function attachRefs(p, refs) {
  for (const ref of refs) {
    if (!(await p.setFile(IMAGE_INPUT, ref))) throw new Error('campo de upload de imagem não encontrado');
  }
  if (!refs.length) return;
  // Upload terminado = botão Enviar habilitado de novo.
  const isReady = await p.waitFor(() => p.evaluate(`(() => { const b = ${SEND_BUTTON}; return !!b && !b.disabled; })()`), 60000);
  if (!isReady) throw new Error('upload da referência não terminou em 60 s');
}

// O chatgpt.com restaura rascunho no compositor de chat novo: limpa antes e confere o texto exato antes de enviar.
// (Sem isso, o prompt anterior ia colado na frente do novo e a imagem saía do prompt errado.)
// Devolve os src de imagens geradas que já estavam na tela NO MOMENTO do clique (nenhuma delas conta como resultado).
async function sendPrompt(p, prompt) {
  await p.evaluate(`(() => { const el = document.querySelector('.ProseMirror'); el.focus(); document.execCommand('selectAll', false); document.execCommand('delete', false); document.execCommand('insertText', false, ${JSON.stringify(prompt)}); })()`);
  await p.sleep(500);
  // Conferir o texto e clicar no mesmo passo: nada muda o compositor entre um e outro.
  const sent = await p.evaluate(`(() => {
    const norm = t => t.replace(/\\s+/g, ' ').trim();
    const composed = norm(document.querySelector('.ProseMirror')?.innerText || '');
    if (composed !== norm(${JSON.stringify(prompt)})) return { error: 'compositor não ficou só com o prompt (rascunho preso?): ' + composed.slice(0, 120) };
    const b = ${SEND_BUTTON};
    if (!b || b.disabled) return { error: 'botão Enviar indisponível' };
    const before = ${GENERATED_IMAGES}.map(img => img.src);
    b.click();
    return { before };
  })()`);
  if (sent.error) throw new Error(sent.error);
  return new Set(sent.before);
}

// Pronto = apareceram imagens novas, todas carregadas, e nada mudou por STABLE_POLLS leituras seguidas.
// Texto da página DEPOIS do prompt enviado: o próprio prompt não pode disparar detector de erro.
const replyAfter = (tail, promptTail) => { const at = tail.lastIndexOf(promptTail); return at < 0 ? '' : tail.slice(at + promptTail.length); };

async function waitImages(p, preexisting, timeoutS, prompt) {
  const promptTail = prompt.replace(/\s+/g, ' ').trim().slice(-60);
  const end = Date.now() + timeoutS * 1000;
  let last = '', stable = 0;
  while (Date.now() < end) {
    await p.sleep(POLL_MS);
    // A mesma imagem pode aparecer em mais de um <img> (prévia + ampliação): 1 por src.
    const byId = new Map();
    for (const img of (await p.evaluate(GENERATED_IMAGES)).filter(i => !preexisting.has(i.src))) if (!byId.has(img.src) || img.isLoaded) byId.set(img.src, img);
    const fresh = [...byId.values()];
    if (!fresh.length) {
      const reply = replyAfter(await p.evaluate(TAIL_TEXT), promptTail);
      if (RETRYABLE_ERROR.test(reply)) return { failure: 'retry', reply: reply.slice(-200) };
      if (FATAL_ERROR.test(reply)) return { failure: 'fatal', reply: reply.slice(-250) };
    }
    const key = fresh.map(img => img.src + '|' + img.w + 'x' + img.h).join(',');
    const isLoaded = fresh.length > 0 && fresh.every(img => img.isLoaded);
    stable = isLoaded && key === last ? stable + 1 : 0;
    last = key;
    if (stable >= STABLE_POLLS) return { srcs: fresh.map(img => img.src) };
  }
  return { failure: 'timeout' };
}

// Baixa pelos src já capturados (não depende de a imagem continuar no DOM) e exige todos.
async function saveImages(p, srcs, out) {
  const blobs = await p.evaluate(`(async () => Promise.all(${JSON.stringify(srcs)}.map(async src => {
    const b = await (await fetch(src)).blob();
    const bmp = await createImageBitmap(b);
    return new Promise(ok => { const r = new FileReader(); r.onload = () => ok({ type: b.type, data: r.result.split(',')[1], w: bmp.width, h: bmp.height }); r.readAsDataURL(b); });
  })))()`);
  if (!blobs || blobs.length !== srcs.length) throw new Error('baixou ' + (blobs?.length || 0) + ' de ' + srcs.length + ' imagens');
  const ext = path.extname(out), base = out.slice(0, out.length - ext.length);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  return blobs.map((b, i) => {
    const file = i === 0 ? out : base + '_' + (i + 1) + ext;
    fs.writeFileSync(file, Buffer.from(b.data, 'base64'));
    return { file, w: b.w, h: b.h, type: b.type };
  });
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const started = Date.now();
  const conn = await connect();
  try {
    const p = await page(conn, CHATGPT_URL, 'chatgpt.com');
    await openChat(p, args);
    const isLoggedIn = await p.waitFor(() => p.evaluate(IS_LOGGED_IN), 20000);
    if (args.isStatus) return print({ loggedIn: !!isLoggedIn, url: await p.evaluate('location.href') });
    if (!isLoggedIn) throw new Error('chatgpt.com não está logado neste navegador (faça login e rode de novo)');
    let preexisting = new Set(), result = {};
    const conversationUrl = args.chat || (args.isContinue ? await p.evaluate('location.href') : null);
    for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
      if (attempt > 1 && conversationUrl) { await p.navigate(conversationUrl); await p.waitFor(() => p.evaluate(IS_LOGGED_IN), 20000); }
      if (attempt > 1 && !conversationUrl) await openChat(p, { ...args, isContinue: false });
      await attachRefs(p, args.refs);
      preexisting = await sendPrompt(p, args.prompt);
      result = await waitImages(p, preexisting, args.timeout, args.prompt);
      if (result.failure !== 'retry') break;
    }
    if (!result.srcs) {
      const shot = args.out.replace(/\.[^.\/]+$/, '') + '_erro.png';
      fs.mkdirSync(path.dirname(shot), { recursive: true });
      await p.screenshot(shot);
      const error = result.failure === 'timeout' ? 'nenhuma imagem em ' + args.timeout + ' s' : result.failure === 'fatal' ? 'chatgpt recusou ou limitou' : 'chatgpt falhou ' + MAX_ATTEMPTS + 'x';
      return print({ error, reply: result.reply || (await p.evaluate(TAIL_TEXT)).slice(-250), screenshot: shot, chat: await p.evaluate('location.href') }), process.exitCode = 1;
    }
    const files = await saveImages(p, result.srcs, args.out);
    print({ files, chat: await p.evaluate('location.href'), seconds: Math.round((Date.now() - started) / 1000) });
  } finally { conn.close(); }
}

main().catch(error => { print({ error: error.message }); process.exit(1); });
