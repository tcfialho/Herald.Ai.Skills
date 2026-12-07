#!/usr/bin/env node
// Julgamento comparativo de estilo (REF × anterior × nova). Juiz padrão: codex (variou ±2–3 nas medições; o agy ±5, com críticas contraditórias).
// Diferença ≤ TIE_POINTS entre A e B = empate (dentro do ruído do juiz).
// Uso: node judge.mjs --ref ref.png --a anterior.png --b nova.png --out <dir> [--labels V7,V8] [--context "o que é"] [--threshold 80] [--judges codex|agy|codex,agy]
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawn } from 'node:child_process';

const DEFAULT_THRESHOLD = 80;
const TIE_POINTS = 3;
const JUDGE_TIMEOUT_S = 900;
// O .sh nao executa direto no Windows; o delegate.py e o mesmo programa nos dois sistemas.
const AGY = path.join(os.homedir(), '.claude/skills/delegate-to-agy/scripts/delegate.py');
const PYTHON = process.platform === 'win32' ? 'python' : 'python3';
const print = obj => console.log(JSON.stringify(obj));

function parseArgs(argv) {
  const args = { labels: ['A', 'B'], threshold: DEFAULT_THRESHOLD, context: '', judges: ['codex'] };
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i], next = () => argv[++i];
    if (key === '--ref') args.ref = path.resolve(next());
    else if (key === '--a') args.a = path.resolve(next());
    else if (key === '--b') args.b = path.resolve(next());
    else if (key === '--out') args.out = path.resolve(next());
    else if (key === '--labels') args.labels = next().split(',');
    else if (key === '--context') args.context = next();
    else if (key === '--context-file') args.context = fs.readFileSync(next(), 'utf8').trim();
    else if (key === '--threshold') args.threshold = Number(next());
    else if (key === '--judges') args.judges = next().split(',');
    else throw new Error('argumento desconhecido: ' + key);
  }
  for (const k of ['ref', 'a', 'b', 'out']) if (!args[k]) throw new Error('falta --' + k);
  const [A, B] = args.labels;
  if (args.labels.length !== 2 || A === B || ![A, B].every(l => /^[A-Za-z0-9]{1,12}$/.test(l))) throw new Error('--labels precisa de 2 rótulos distintos alfanuméricos (ex.: V1,V2)');
  if (!args.judges.length || !args.judges.every(j => j === 'codex' || j === 'agy')) throw new Error('--judges: codex, agy ou codex,agy');
  if (!Number.isFinite(args.threshold) || args.threshold < 0 || args.threshold > 100) throw new Error('--threshold entre 0 e 100');
  for (const k of ['ref', 'a', 'b']) if (!fs.existsSync(args[k])) throw new Error('não existe: ' + args[k]);
  return args;
}

function buildPrompt({ ref, a, b, labels: [A, B], context }) {
  return `Você é um diretor de arte MUITO exigente. Julgue a consistência de estilo de duas versões contra a referência.
Imagens (anexadas nesta ordem): REF = ${ref} (fonte da verdade do estilo); ${A} = ${a} (melhor versão anterior); ${B} = ${b} (versão nova).
${context ? 'Contexto: ' + context + '\n' : ''}Critérios (seja crítico): traço/contorno, paleta e gradientes, nível de detalhe vs REF (nem mais detalhado nem mais pobre), proporções e peso visual entre os itens, tipografia (se houver), legibilidade no tamanho de uso, coerência do conjunto, defeitos de recorte (halo, buracos, cortes). Avalie o TODO, não só detalhes: diga se a nova regrediu em algo.
Responda SOMENTE neste formato, curto e denso:
NOTA_${A}: <0-100>
NOTA_${B}: <0-100>
MELHOR: <${A}|${B}> — <1 frase>
REGRESSOES_DE_${B}_VS_${A}: <bullets ou "nenhuma">
JUSTIFICATIVA (obrigatória para nota < 90): <bullets>
ITENS_FRACOS: <item (versão): problema>
MELHORIAS_PROMPT: <bullets concretos>
MELHORIAS_POS_PROCESSAMENTO: <bullets concretos>`;
}

const KILL_GRACE_MS = 5000;
// stdout e stderr separados: só a resposta (stdout) de uma execução que terminou bem vale como veredito.
function run(cmd, argv, { input, timeoutS }) {
  return new Promise(ok => {
    let stdout = '', stderr = '', isDone = false;
    const finish = result => { if (isDone) return; isDone = true; clearTimeout(timer); clearTimeout(killer); ok(result); };
    const child = spawn(cmd, argv, { stdio: ['pipe', 'pipe', 'pipe'] });
    child.stdout.on('data', d => { stdout += d; });
    child.stderr.on('data', d => { stderr += d; });
    child.on('error', error => finish({ code: -1, stdout, stderr: stderr + '\n' + error.message }));
    child.stdin.on('error', () => {});
    let killer;
    const timer = setTimeout(() => { child.kill('SIGTERM'); killer = setTimeout(() => { child.kill('SIGKILL'); finish({ code: 124, stdout, stderr: stderr + '\ntimeout' }); }, KILL_GRACE_MS); }, timeoutS * 1000);
    child.on('close', code => finish({ code, stdout, stderr }));
    child.stdin.end(input || '');
  });
}

// Última ocorrência: o codex ecoa o prompt (com os placeholders) antes da resposta.
function parseVerdict(text, [A, B]) {
  const last = (re) => { const all = [...text.matchAll(re)]; return all.length ? all.at(-1)[1] : null; };
  const score = s => (s !== null && Number(s) >= 0 && Number(s) <= 100 ? Number(s) : null);
  const scoreA = last(new RegExp('NOTA_' + A + ':\\s*\\**\\s*(\\d{1,3})', 'g'));
  const scoreB = last(new RegExp('NOTA_' + B + ':\\s*\\**\\s*(\\d{1,3})', 'g'));
  const best = last(new RegExp('MELHOR:\\s*\\**\\s*(' + A + '|' + B + ')\\b', 'g'));
  return { [A]: score(scoreA), [B]: score(scoreB), melhor: best };
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  fs.mkdirSync(args.out, { recursive: true });
  const prompt = buildPrompt(args);
  const tag = args.labels.join('_');
  const RUNNERS = {
    codex: () => run('codex', ['exec', '--skip-git-repo-check', '-s', 'read-only', '-i', args.ref, '-i', args.a, '-i', args.b, '-'], { input: prompt, timeoutS: JUDGE_TIMEOUT_S }),
    agy: () => run(PYTHON, ['-X', 'utf8', AGY, '--dir', path.dirname(args.b), '--dir', path.dirname(args.a), '--dir', path.dirname(args.ref), '--timeout', String(JUDGE_TIMEOUT_S), '--', prompt + '\nAbra e OLHE as 3 imagens pelos caminhos. Resposta inteira dentro de <RESULT>.'], { timeoutS: JUDGE_TIMEOUT_S + 60 }),
  };
  const results = await Promise.all(args.judges.map(j => RUNNERS[j]()));
  const files = {}, verdict = {};
  args.judges.forEach((judge, i) => {
    const r = results[i];
    files[judge] = path.join(args.out, 'juiz_' + judge + '_' + tag + '.txt');
    fs.writeFileSync(files[judge], r.stdout + '\n--- stderr ---\n' + r.stderr);
    verdict[judge] = r.code === 0 ? parseVerdict(r.stdout, args.labels) : { erro: 'saiu com código ' + r.code };
  });
  const B = args.labels[1];
  const approved = Object.values(verdict).map(v => v[B]).every(score => typeof score === 'number' && score >= args.threshold);
  const missing = Object.entries(verdict).filter(([, v]) => typeof v[B] !== 'number').map(([k]) => k);
  const [A] = args.labels;
  const ties = Object.entries(verdict).filter(([, v]) => typeof v[A] === 'number' && typeof v[B] === 'number' && Math.abs(v[A] - v[B]) <= TIE_POINTS).map(([k]) => k);
  print({ ...verdict, aprovado: approved, ...(ties.length ? { empate: ties } : {}), threshold: args.threshold, ...(missing.length ? { sem_nota: missing } : {}), files });
}

main().catch(error => { print({ error: error.message }); process.exit(1); });
