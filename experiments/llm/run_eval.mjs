// Measure an in-browser model on cases.json, in headless Chrome on this machine's GPU.
//   node --experimental-websocket experiments/llm/run_eval.mjs <model id> <dev|test> [chrome profile dir]
// Writes experiments/llm/results/<model>_<split>.json. The profile dir caches the downloaded model.
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const CHROME = process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const [model, split = 'dev', profile = join(tmpdir(), 'cuecordia-llm-profile')] = process.argv.slice(2);
if (!model) throw new Error('give a model id, e.g. Qwen3.5-0.8B-q4f16_1-MLC');

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json' };
const server = createServer((req, res) => {
  const path = normalize(join(ROOT, decodeURIComponent(req.url.split('?')[0])));
  try {
    if (!path.startsWith(ROOT)) throw new Error('outside');
    const body = readFileSync(path);
    res.writeHead(200, { 'content-type': TYPES[extname(path)] || 'application/octet-stream', 'cache-control': 'no-store' });
    res.end(body);
  } catch { res.writeHead(404); res.end(); }
});
// a fixed port: the browser keeps downloaded models per address
await new Promise((r) => server.listen(8791, '127.0.0.1', r));

const debugPort = 9400 + (process.pid % 200);
const chrome = spawn(CHROME, ['--headless=new', '--enable-unsafe-webgpu', '--use-angle=metal', `--remote-debugging-port=${debugPort}`,
  `--user-data-dir=${profile}`, 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let target;
for (let i = 0; i < 100 && !target; i++) {
  await sleep(200);
  target = await fetch(`http://127.0.0.1:${debugPort}/json`).then((r) => r.json()).then((l) => l.find((t) => t.type === 'page')).catch(() => null);
}
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0;
const waiting = new Map();
ws.addEventListener('message', (e) => {
  const m = JSON.parse(e.data);
  if (m.method === 'Runtime.exceptionThrown') console.error('page error:', m.params.exceptionDetails.exception?.description);
  waiting.get(m.id)?.(m);
  waiting.delete(m.id);
});
const send = (method, params = {}) => new Promise((r) => { waiting.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
const js = async (expression) => {
  const m = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (m.error || m.result.exceptionDetails) throw new Error(JSON.stringify(m.error || m.result.exceptionDetails.exception));
  return m.result.result.value;
};

try {
  await send('Runtime.enable');
  await send('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/experiments/llm/eval.html` });
  await sleep(1500);
  const ticker = setInterval(async () => console.error('  ', await js('window.progress').catch(() => '')), 30000);
  const result = await js(`window.evaluate(${JSON.stringify(model)}, ${JSON.stringify(split)})`).finally(() => clearInterval(ticker));
  const ok = (r) => r.got.action === r.action && r.got.place === r.place;
  const still = result.rows.filter((r) => r.action === 'none' || r.action === 'stop');
  const summary = {
    sentences: result.rows.length,
    right: result.rows.filter(ok).length,
    should_not_move: still.length,
    would_move_anyway: still.filter((r) => !['none', 'stop'].includes(r.got.action)).length,
    median_ms: result.rows.map((r) => r.ms).sort((a, b) => a - b)[Math.floor(result.rows.length / 2)],
    load_seconds: Math.round(result.loadSeconds),
  };
  mkdirSync(join(ROOT, 'experiments/llm/results'), { recursive: true });
  writeFileSync(join(ROOT, `experiments/llm/results/${model}_${split}.json`), `${JSON.stringify({ model, split, summary, rows: result.rows }, null, 1)}\n`);
  console.log(model, split, JSON.stringify(summary));
  for (const r of result.rows.filter((x) => !ok(x))) console.log('  wrong:', r.text, '| want', r.action, r.place, '| got', r.got.action, r.got.place);
} finally {
  chrome.kill();
  server.close();
  ws.close();
}
