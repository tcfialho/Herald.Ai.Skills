#!/usr/bin/env node
// Publica um AAB numa faixa do Google Play. Com chave de conta de serviço, usa a API oficial (rápida, sem
// navegador); sem chave, ou se a API recusar a chave, usa o Play Console pelo navegador logado (CDP).
// Uso: node play-publish.mjs --dev <idConta> --app <idApp> --aab <arquivo.aab> [--track internal-testing] [--publish]
//      Chave: --key <conta-de-servico.json> (ou PLAY_SA_KEY) e --package <pacote.android>; sem elas, só navegador.
//      node play-publish.mjs --dev .. --app .. --status            (só lê a faixa)
//      node play-publish.mjs --dev .. --app .. --resume --publish  (publica o rascunho já salvo)
// Opções: --track-url <url> (faixa de teste fechado), --allow-warning <regex> (avisos aceitos; padrão: desofuscação).
// Saída: uma linha JSON. Código 0 = ok, 2 = parou antes de publicar (ver motivo), 1 = erro.
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { connect, page } from './cdp.mjs';
import { playApi, PlayApiError } from './play-api.mjs';

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf('--' + name); return i < 0 ? undefined : (args[i + 1] && !args[i + 1].startsWith('--') ? args[i + 1] : true); };
const DEV = opt('dev'), APP = opt('app'), AAB = opt('aab');
const TRACK = opt('track') || 'internal-testing';
const PUBLISH = !!opt('publish'), RESUME = !!opt('resume'), STATUS = !!opt('status');
const ALLOW = new RegExp(opt('allow-warning') || 'desofuscação|deobfuscation', 'i');
const UPLOAD_TIMEOUT_MS = 6 * 60 * 1000;
const SHOT = path.join(os.tmpdir(), 'play-publish-' + Date.now() + '.png');
const KEY = opt('key') || process.env.PLAY_SA_KEY, PACKAGE = opt('package');
// Nome da faixa na URL do Console -> nome na API.
const API_TRACKS = { 'internal-testing': 'internal', 'closed-testing': 'alpha', 'open-testing': 'beta', production: 'production' };
// Textos do Console em português e inglês (o inglês não foi visto ao vivo; o português foi).
const T = {
  create: /^(Criar nova versão|Create new release)$/i,
  edit: /^(Editar versão|Edit release)$/i,
  saveDraft: /^(Salvar como rascunho|Save as draft)$/i,
  next: /^(Avançar|Next)$/i,
  publish: /^(Salvar e publicar|Save and publish|Start rollout.*)$/i,
  showMore: /^(Mostrar mais|Show more)$/i,
  uploading: /Fazendo upload|otimizado para distribui|Uploading|optimized for distribution/i,
  saved: /Alterações salvas|Changes saved/i,
  review: /Visualizar e confirmar|Review and/i,
  locked: /ainda não tem o acesso de produção|fica disponível quando você tem o acesso de produção|production access/i,
};
const out = { track: TRACK, via: 'browser' };
const done = (code, extra = {}) => { console.log(JSON.stringify({ ...out, ...extra })); process.exit(code); };
if (!DEV || !APP || (!STATUS && !RESUME && !AAB)) done(1, { error: 'faltou --dev, --app ou --aab' });
if (AAB && !fs.existsSync(AAB)) done(1, { error: 'AAB não encontrado: ' + AAB });
// Qualquer falha inesperada (navegador fechado, aba caída, prazo do CDP) sai como JSON, nunca como pilha de erro.
process.on('uncaughtException', error => done(1, { error: error.message }));
process.on('unhandledRejection', error => done(1, { error: error?.message || String(error) }));

// API primeiro, quando há chave e pacote. --resume e --track-url são coisas do navegador (rascunho/faixa fechada própria).
if (KEY && PACKAGE && !RESUME && !opt('track-url') && API_TRACKS[TRACK]) {
  try {
    const api = await playApi(KEY, PACKAGE);
    if (STATUS) done(0, { via: 'api', ...(await api.status(API_TRACKS[TRACK])) });
    const result = await api.publish(API_TRACKS[TRACK], path.resolve(AAB), { commit: PUBLISH });
    done(0, { via: 'api', ...result });
  } catch (error) {
    // Chave recusada ou sem permissão: cai para o navegador. Outros erros (AAB recusado, versão repetida) param aqui.
    const isAuth = error instanceof PlayApiError && error.isAuth;
    if (!isAuth) done(error instanceof PlayApiError && error.status < 500 ? 2 : 1, { via: 'api', error: error.message });
    out.apiFallback = error.message;
  }
}

const trackUrl = opt('track-url') || `https://play.google.com/console/u/0/developers/${DEV}/app/${APP}/tracks/${TRACK}`;
const conn = await connect();
const p = await page(conn, trackUrl, '/app/' + APP + '/');
await p.navigate(trackUrl);
const fail = async (code, error) => done(code, { error, screenshot: await p.screenshot(SHOT) });

// 1. Estado atual da faixa.
const trackText = await p.waitFor(async () => { const t = await p.text(); return /Última versão|Latest release|Criar nova versão|Create new release|acesso de produção|production access/i.test(t) && t; }, 30000);
if (!trackText) await fail(1, 'faixa não carregou (URL certa? login?)');
if (T.locked.test(trackText)) await fail(2, 'faixa bloqueada: a conta ainda não tem acesso de produção');
const latest = trackText.match(/(?:Última versão|Latest release): ([^\n]+)/);
out.before = latest ? latest[1].trim() : null;
if (STATUS) {
  const status = trackText.match(/(Disponível para [^\n•]+|Available to [^\n•]+|Em revisão|In review|Rascunho|Draft)/);
  done(0, { status: status ? status[1].trim() : null });
}

// 2. Abre a versão (nova ou o rascunho) e envia o AAB.
if (!(await p.clickText(RESUME ? T.edit : T.create))) await fail(1, RESUME ? 'não há rascunho para editar' : 'botão de nova versão não encontrado (já existe rascunho? use --resume)');
if (!(await p.waitFor(async () => /Pacotes de apps|App bundles/i.test(await p.text()), 20000))) await fail(1, 'formulário da versão não abriu');
if (!RESUME) {
  await p.sleep(1500);
  if (!(await p.setFile('input[type=file][accept*=".aab"]', path.resolve(AAB)))) await fail(1, 'campo de upload não encontrado');
  const name = path.basename(AAB);
  const version = await p.waitFor(async () => {
    const t = await p.text();
    if (T.uploading.test(t)) return null;
    const i = t.indexOf(name);
    const m = i < 0 ? null : t.slice(i, i + 1200).match(/\n(\d+) \(([^)\n]+)\)\n/);
    return m ? m[1] + ' (' + m[2] + ')' : null;
  }, UPLOAD_TIMEOUT_MS, 3000);
  if (!version) { const t = await p.text(); const i = t.indexOf(name); await fail(1, 'upload não terminou ou foi recusado: ' + t.slice(i, i + 400).replace(/\n+/g, ' | ')); }
  out.uploaded = version;
}

// 3. Salva o rascunho sempre que o botão aparece.
if (await p.clickText(T.saveDraft)) out.draftSaved = !!(await p.waitFor(async () => T.saved.test(await p.text()), 15000));

// 4. Revisão: lê erros e avisos.
if (!(await p.clickText(T.next))) await fail(1, 'botão Avançar não encontrado');
if (!(await p.waitFor(async () => { const t = await p.text(); return T.review.test(t) && /Salvar e publicar|Save and publish|Start rollout/i.test(t); }, 30000))) await fail(1, 'tela de revisão não abriu');
// Abre a lista de avisos e espera aparecer (sem isso, um aviso novo passaria despercebido).
if (await p.clickText(T.showMore)) await p.waitFor(async () => /Mostrar menos|Show less/i.test(await p.text()), 10000);
await p.sleep(500);
const reviewText = await p.text();
const counts = [...reviewText.matchAll(/(\d+) (erros?|avisos?|errors?|warnings?)\b/gi)].map(m => m[0]);
const start = reviewText.search(/Erros, alertas e mensagens|Errors, warnings and messages/i);
const end = reviewText.search(/Alterações nos dispositivos compatíveis|Device compatibility changes/i);
const messages = start < 0 ? '' : reviewText.slice(start, end > start ? end : start + 1500);
out.messages = messages.replace(/\b(warning|error|expand_less|expand_more|info)\b/g, '').replace(/\s*\n\s*/g, ' | ').slice(0, 900);
const hasErrors = counts.some(c => /erro|error/i.test(c) && !/^0 /.test(c));
const warnings = messages.split(/\n(?=Aviso|Warning)/).slice(1);
const unexpected = warnings.filter(w => !ALLOW.test(w));
out.counts = counts;
if (hasErrors) await fail(2, 'a versão tem erros: corrija antes de publicar (rascunho salvo)');
if (unexpected.length) done(2, { stopped: 'aviso não previsto; leia "messages" e rode de novo com --resume --publish --allow-warning <regex>' });
if (!PUBLISH) done(0, { stopped: 'rascunho salvo e revisado; rode com --resume --publish para publicar' });

// 5. Publica e confirma no diálogo.
if (!(await p.clickText(T.publish, { last: true }))) await fail(1, 'botão de publicar não encontrado');
if (!(await p.waitFor(() => p.clickText(T.publish, { inDialog: true }), 15000))) await fail(1, 'diálogo de confirmação não apareceu');
const after = await p.waitFor(async () => { const t = await p.text(); const m = t.match(/(?:Última versão|Latest release): ([^\n]+)/); return m && !/Visualizar e confirmar|Review and/i.test(t) && m[1].trim() !== out.before ? t : null; }, 60000);
if (!after) await fail(1, 'não confirmou a publicação na faixa');
out.after = after.match(/(?:Última versão|Latest release): ([^\n]+)/)[1].trim();
const status = after.match(/(Disponível para [^\n•]+|Available to [^\n•]+|Em revisão|In review)/);
out.status = status ? status[1].trim() : null;
out.published = true;
conn.close();
done(0);
