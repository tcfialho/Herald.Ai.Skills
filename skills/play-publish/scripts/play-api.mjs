// Google Play Developer API (androidpublisher v3) com chave de conta de serviço. Sem dependências.
// Fluxo: edits.insert -> bundles.upload -> tracks.update -> edits.commit.
import fs from 'node:fs';
import crypto from 'node:crypto';

const API = 'https://androidpublisher.googleapis.com/androidpublisher/v3/applications/';
const UPLOAD = 'https://androidpublisher.googleapis.com/upload/androidpublisher/v3/applications/';
const b64url = data => Buffer.from(data).toString('base64url');

export class PlayApiError extends Error {
  constructor(message, status, isAuth = false) { super(message); this.status = status; this.isAuth = isAuth; }
}
const readJson = async res => { const text = await res.text(); try { return text ? JSON.parse(text) : {}; } catch { return { error: { message: text.slice(0, 200) } }; } };

async function accessToken(keyFile) {
  let key;
  // Não repassa a mensagem do JSON.parse: ela pode trazer um trecho da chave.
  try { key = JSON.parse(fs.readFileSync(keyFile, 'utf8')); } catch { throw new PlayApiError('chave inválida: o arquivo não é um JSON de conta de serviço', 0, true); }
  if (!key.private_key || !key.client_email) throw new PlayApiError('chave inválida: faltam private_key/client_email', 0, true);
  const now = Math.floor(Date.now() / 1000);
  const header = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const claims = b64url(JSON.stringify({ iss: key.client_email, scope: 'https://www.googleapis.com/auth/androidpublisher', aud: key.token_uri, iat: now, exp: now + 3600 }));
  let signature;
  try { signature = crypto.sign('RSA-SHA256', Buffer.from(header + '.' + claims), key.private_key).toString('base64url'); }
  catch { throw new PlayApiError('chave inválida: private_key ilegível', 0, true); }
  const res = await fetch(key.token_uri, { method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' }, signal: AbortSignal.timeout(30000),
    body: new URLSearchParams({ grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer', assertion: header + '.' + claims + '.' + signature }) });
  const body = await readJson(res);
  // 400/401 do OAuth = chave revogada ou recusada (vale tentar o navegador); 5xx = Google fora do ar (não vale).
  if (!res.ok) throw new PlayApiError('token: ' + (body.error_description || body.error?.message || body.error || res.statusText), res.status, res.status < 500);
  return body.access_token;
}

export async function playApi(keyFile, pkg) {
  const token = await accessToken(keyFile);
  const call = async (method, url, body, contentType = 'application/json') => {
    const isUpload = contentType !== 'application/json';
    const res = await fetch(url, { method, headers: { authorization: 'Bearer ' + token, ...(body ? { 'content-type': contentType } : {}) },
      body: body && !isUpload ? JSON.stringify(body) : body, signal: AbortSignal.timeout(isUpload ? 10 * 60000 : 60000) });
    const data = await readJson(res);
    if (!res.ok) {
      const message = data.error?.message || res.statusText;
      const isAuth = res.status === 401 || res.status === 403 && /permission|not been used|disabled|forbidden/i.test(message);
      throw new PlayApiError(message, res.status, isAuth);
    }
    return data;
  };
  const base = API + encodeURIComponent(pkg) + '/edits';
  const insert = async () => (await call('POST', base)).id;
  const discard = id => call('DELETE', base + '/' + id).catch(() => {});
  const describe = release => release ? (release.name || release.versionCodes?.join(',')) : null;
  const STATUS = { completed: 'disponível', draft: 'rascunho', inProgress: 'em lançamento gradual', halted: 'interrompida' };
  const latest = track => (track.releases || []).slice().sort((a, b) => Math.max(...(b.versionCodes || [0])) - Math.max(...(a.versionCodes || [0])))[0];
  return {
    // Só leitura: abre um edit, lê a faixa e descarta.
    async status(trackName) {
      const id = await insert();
      try {
        const track = await call('GET', base + '/' + id + '/tracks/' + trackName);
        const release = latest(track);
        return { before: describe(release), status: release ? STATUS[release.status] || release.status : null };
      } finally { await discard(id); }
    },
    // Envia o AAB e lança na faixa. commit=false valida tudo e descarta (equivale ao rascunho revisado).
    async publish(trackName, aabFile, { commit, releaseName }) {
      const id = await insert();
      try {
        const before = latest(await call('GET', base + '/' + id + '/tracks/' + trackName));
        const bundle = await call('POST', UPLOAD + encodeURIComponent(pkg) + '/edits/' + id + '/bundles?uploadType=media', fs.readFileSync(aabFile), 'application/octet-stream');
        const release = { versionCodes: [String(bundle.versionCode)], status: 'completed', ...(releaseName ? { name: releaseName } : {}) };
        await call('PUT', base + '/' + id + '/tracks/' + trackName, { track: trackName, releases: [release] });
        const out = { before: describe(before), uploaded: String(bundle.versionCode) };
        if (!commit) {
          await call('POST', base + '/' + id + ':validate');
          await discard(id);
          return { ...out, stopped: 'validado pela API e descartado; rode com --publish para publicar' };
        }
        await call('POST', base + '/' + id + ':commit');
        // Já publicou: daqui em diante nenhum erro pode virar falha (nem cair para o navegador e publicar de novo).
        const after = await (async () => { const check = await insert(); try { return latest(await call('GET', base + '/' + check + '/tracks/' + trackName)); } finally { await discard(check); } })().catch(() => null);
        return { ...out, after: describe(after), status: after ? STATUS[after.status] || after.status : null, published: true };
      } catch (error) { await discard(id); throw error; }
    }
  };
}
