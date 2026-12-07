#!/usr/bin/env node
// Publica uma pasta estática na Cloudflare Pages (wrangler) e confere, arquivo por arquivo, que o site serve o que foi enviado.
// Uso: CLOUDFLARE_API_TOKEN=... node pages-publish.mjs --project <nome> --dir <pasta> [--url https://dominio]
//        [--account <idConta>] [--branch main] [--build "<comando>"] [--files a.js,b.html] [--verify-only]
// O token vem só do ambiente (nunca por argumento). Saída: uma linha JSON. Código 0 = publicado e conferido.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { execSync, spawnSync } from 'node:child_process';

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf('--' + name); return i < 0 ? undefined : (args[i + 1] && !args[i + 1].startsWith('--') ? args[i + 1] : true); };
const PROJECT = opt('project'), BRANCH = opt('branch') || 'main';
const DIR = opt('dir') && path.resolve(opt('dir'));
const URL_BASE = (opt('url') || (PROJECT && 'https://' + PROJECT + '.pages.dev') || '').replace(/\/$/, '');
const VERIFY_TRIES = 8, VERIFY_GAP_MS = 5000, AUTO_FILES = 3;
const out = { project: PROJECT, url: URL_BASE };
const done = (code, extra = {}) => { console.log(JSON.stringify({ ...out, ...extra })); process.exit(code); };
if (!PROJECT || !opt('dir')) done(1, { error: 'faltou --project ou --dir' });

if (opt('build')) {
  try { execSync(opt('build'), { stdio: ['ignore', 'ignore', 'pipe'] }); } catch (error) { done(1, { error: 'build falhou: ' + String(error.stderr || error.message).slice(-600) }); }
}
if (!fs.existsSync(DIR)) done(1, { error: 'pasta não existe: ' + DIR });

if (!opt('verify-only')) {
  if (!process.env.CLOUDFLARE_API_TOKEN) done(1, { error: 'defina CLOUDFLARE_API_TOKEN no ambiente' });
  const env = { ...process.env };
  if (opt('account')) env.CLOUDFLARE_ACCOUNT_ID = opt('account');
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'pages-publish-')); // fora do projeto: o wrangler não lê configs locais
  // No Windows o npx e um .cmd, que o Node so executa via shell (e o shell quebraria caminhos com espaco).
  const npx = process.platform === 'win32'
    ? [process.execPath, [path.join(path.dirname(process.execPath), 'node_modules', 'npm', 'bin', 'npx-cli.js')]]
    : ['npx', []];
  const r = spawnSync(npx[0], [...npx[1], '-y', 'wrangler@4', 'pages', 'deploy', DIR, '--project-name', PROJECT, '--branch', BRANCH, '--commit-dirty=true'], { cwd: work, env, encoding: 'utf8' });
  fs.rmSync(work, { recursive: true, force: true });
  const log = (r.stdout || '') + (r.stderr || '');
  if (r.status !== 0) done(1, { error: 'wrangler falhou', log: log.slice(-800) });
  out.deployment = (log.match(/https:\/\/[a-z0-9]+\.[a-z0-9-]+\.pages\.dev/) || [null])[0];
  out.uploaded = (log.match(/Uploaded (\d+) files? \((\d+) already uploaded\)/) || [null])[0];
}

// Arquivos conferidos: index.html, os pedidos em --files e os maiores .js/.css.
const walk = dir => fs.readdirSync(dir, { withFileTypes: true }).flatMap(e => e.isDirectory() ? walk(path.join(dir, e.name)) : [path.join(dir, e.name)]);
const all = walk(DIR).map(f => path.relative(DIR, f).split(path.sep).join('/'));
const asked = typeof opt('files') === 'string' ? opt('files').split(',') : [];
const biggest = all.filter(f => /\.(js|css)$/.test(f)).sort((a, b) => fs.statSync(path.join(DIR, b)).size - fs.statSync(path.join(DIR, a)).size).slice(0, AUTO_FILES);
const files = [...new Set([...(all.includes('index.html') ? ['index.html'] : []), ...asked, ...biggest])];
// A Pages serve "x/index.html" em "x/" e "pagina.html" em "pagina" (sem extensão).
const urlPath = f => f === 'index.html' ? '/' : f.endsWith('/index.html') ? '/' + f.slice(0, -10) : f.endsWith('.html') ? '/' + f.slice(0, -5) : '/' + f;
const sha = buffer => crypto.createHash('sha256').update(buffer).digest('hex');
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
let pending = files;
const checked = {};
for (let attempt = 0; attempt < VERIFY_TRIES && pending.length; attempt++) {
  if (attempt) await sleep(VERIFY_GAP_MS);
  const still = [];
  for (const f of pending) {
    if (!fs.existsSync(path.join(DIR, f))) { checked[f] = 'não existe na pasta'; continue; }
    const res = await fetch(URL_BASE + urlPath(f) + '?v=' + Date.now(), { redirect: 'follow' }).catch(() => null);
    const same = res && res.ok && sha(Buffer.from(await res.arrayBuffer())) === sha(fs.readFileSync(path.join(DIR, f)));
    checked[f] = same ? 'ok' : (res ? 'diferente (HTTP ' + res.status + ')' : 'sem resposta');
    if (!same) still.push(f);
  }
  pending = still;
}
out.checked = checked;
done(Object.values(checked).every(v => v === 'ok') ? 0 : 1);
