#!/usr/bin/env node
// Starts, checks, drives and stops ONE private instance of the app per run.
// Run without arguments for the command list. macOS and Linux only.

import { spawn, spawnSync } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPT_DIR = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(SCRIPT_DIR, '../../../..');
const RUNS = path.join(ROOT, 'reports', 'verify');
const HELP = `verify.mjs <command> [options]      (all commands accept --run <id>; optional while exactly one run is live)

lifecycle
  start [--no-kosit] [--api-token] [--set KEY=VALUE]...   start server + headless browser, print run/base/evidence
  doctor                     read-only: is this instance ours, current and usable?
  env                        shell assignments: RUN BASE EVIDENCE INPUTS [API_TOKEN_FILE]
  leftovers                  fail if the server left files in its private temp directory
  list                       runs under reports/verify and whether they are live
  stop                       stop what start created, delete scratch, keep evidence

browser   (locator: --id ID | --role ROLE --name NAME [--partial] | --css SELECTOR)
  open [PATH]                (re)load the start page, or open another page of the app
  upload FILE [--via click|enter|space|drop]   through the drop zone, then wait for result or error
  example cii|ubl            press the example button, then wait for result or error
  tab invoice|validation|technical|raw
  click LOCATOR | fill LOCATOR --value V | check LOCATOR | uncheck LOCATOR | press KEY
  text [LOCATOR] [--as FILE]             visible text (default: main)
  expect --text T [LOCATOR] [--gone]     wait up to 5 s; case, whitespace and hyphen variants are ignored
  download LOCATOR --as FILE             click and save the browser download as evidence
  print --as BASENAME                    press "Drucken / PDF", save the opened report as .txt, .png and .pdf
  shot NAME                              full-page screenshot + ARIA snapshot`;

class Failure extends Error {}
const fail = (message) => { throw new Failure(message); };
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const sha256 = (data) => createHash('sha256').update(data).digest('hex');
const run = (command, args, options = {}) => spawnSync(command, args, { cwd: ROOT, encoding: 'utf8', ...options });

function parseArgs(argv) {
  const flags = new Set(['no-kosit', 'api-token', 'partial', 'gone']);
  const options = { _: [], set: [] };
  for (let index = 0; index < argv.length; index += 1) {
    const item = argv[index];
    if (!item.startsWith('--')) { options._.push(item); continue; }
    const key = item.slice(2);
    if (flags.has(key)) { options[key] = true; continue; }
    const value = argv[index += 1];
    if (value === undefined) fail(`--${key} needs a value`);
    if (key === 'set') options.set.push(value); else options[key] = value;
  }
  return options;
}

// --- run state -------------------------------------------------------------

const runDir = (id) => path.join(RUNS, id);
const statePath = (id) => path.join(runDir(id), 'scratch', 'state.json');
const processStamp = (pid) => (pid ? run('ps', ['-o', 'lstart=', '-p', String(pid)]).stdout.trim() : '');
// PID plus start time: a recycled PID is never mistaken for our process.
const isOurs = (proc) => Boolean(proc?.pid && proc.stamp && processStamp(proc.pid) === proc.stamp);

function readState(id) {
  try { return JSON.parse(fs.readFileSync(statePath(id), 'utf8')); } catch { return null; }
}

function allRuns() {
  return fs.existsSync(RUNS) ? fs.readdirSync(RUNS).filter((id) => fs.statSync(runDir(id)).isDirectory()).sort() : [];
}

function selectRun(options) {
  const wanted = options.run || process.env.VERIFY_RUN;
  if (wanted) return readState(wanted) || fail(`run ${wanted} has no live state (already stopped?)`);
  const open = allRuns().map(readState).filter(Boolean);
  if (open.length === 1) return open[0];
  return fail(open.length ? `several runs are open, pass --run: ${open.map((s) => s.run).join(', ')}` : 'no open run, use start');
}

function evidenceFile(state, name) {
  if (!name) fail('missing evidence file name');
  if (path.basename(name) !== name) fail('evidence names must not contain directories');
  return path.join(state.evidence, name);
}

function record(state, entry) {
  fs.appendFileSync(path.join(state.evidence, 'actions.jsonl'), `${JSON.stringify({ at: new Date().toISOString(), ...entry })}\n`);
}

// --- environment discovery -------------------------------------------------

// A git worktree has no .venv and no vendor/: fall back to the main checkout for both.
function mainCheckout() {
  const common = run('git', ['rev-parse', '--path-format=absolute', '--git-common-dir']).stdout.trim();
  return common ? path.dirname(common) : ROOT;
}

function findPython() {
  const candidates = [process.env.VERIFY_PYTHON, path.join(ROOT, '.venv/bin/python'), path.join(mainCheckout(), '.venv/bin/python')];
  return candidates.find((item) => item && fs.existsSync(item))
    || fail('no Python environment: run ./scripts/bootstrap_dev.sh (downloads packages) or set VERIFY_PYTHON');
}

function borrowedKosit() {
  const base = path.join(mainCheckout(), 'vendor/kosit');
  if (fs.existsSync(path.join(ROOT, 'vendor/kosit')) || !fs.existsSync(base)) return {};
  const jar = fs.readdirSync(path.join(base, 'validator')).find((name) => name.endsWith('-standalone.jar'));
  return jar ? {
    KOSIT_VALIDATOR_JAR: path.join(base, 'validator', jar),
    KOSIT_SCENARIOS: path.join(base, 'xrechnung/scenarios.xml'),
    KOSIT_REPOSITORIES: path.join(base, 'xrechnung'),
    KOSIT_FACTURX_EXTENDED_SCENARIOS: path.join(base, 'facturx-extended/scenarios.xml'),
    KOSIT_FACTURX_EXTENDED_REPOSITORIES: path.join(base, 'facturx-extended'),
  } : {};
}

function findPlaywright() {
  const cache = path.join(os.homedir(), '.npm/_npx');
  const cached = fs.existsSync(cache)
    ? fs.readdirSync(cache).map((id) => path.join(cache, id, 'node_modules/playwright-core')) : [];
  const version = (dir) => JSON.parse(fs.readFileSync(path.join(dir, 'package.json'), 'utf8')).version;
  const found = [process.env.VERIFY_PLAYWRIGHT, ...cached]
    .filter((dir) => dir && fs.existsSync(path.join(dir, 'package.json')))
    .map((dir) => ({ version: version(dir), chromium: createRequire(import.meta.url)(dir).chromium }))
    .filter(({ chromium }) => fs.existsSync(chromium.executablePath()))
    .sort((a, b) => b.version.localeCompare(a.version, 'en', { numeric: true }));
  return found[0] || fail('no Playwright with a matching Chromium: run "npx -y playwright@1.64.1 install chromium" '
    + '(a download, ask the user first) or set VERIFY_PLAYWRIGHT to a playwright-core directory');
}

function appHash() {
  const digest = createHash('sha256');
  const walk = (dir) => fs.readdirSync(dir, { withFileTypes: true })
    .sort((a, b) => (a.name < b.name ? -1 : 1))
    .forEach((entry) => {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) { if (entry.name !== '__pycache__') walk(full); return; }
      if (entry.name !== '.DS_Store') digest.update(path.relative(ROOT, full)).update('\0').update(fs.readFileSync(full));
    });
  walk(path.join(ROOT, 'app'));
  return digest.digest('hex');
}

function freePort() {
  return new Promise((resolve, reject) => {
    const probe = net.createServer().once('error', reject);
    probe.listen(0, '127.0.0.1', () => { const { port } = probe.address(); probe.close(() => resolve(port)); });
  });
}

async function getJson(url) {
  const response = await fetch(url, { signal: AbortSignal.timeout(5000) });
  if (!response.ok) fail(`${url} answered ${response.status}`);
  return response.json();
}

async function waitFor(check, seconds, message) {
  const deadline = Date.now() + seconds * 1000;
  for (;;) {
    try { const value = await check(); if (value) return value; } catch { /* not ready yet */ }
    if (Date.now() > deadline) fail(message);
    await sleep(150);
  }
}

// --- lifecycle -------------------------------------------------------------

function launch(command, args, logFile, env = process.env) {
  const log = fs.openSync(logFile, 'a');
  // Own process group, so stop also reaches a KoSIT or browser child process.
  const child = spawn(command, args, { cwd: ROOT, env, detached: true, stdio: ['ignore', log, log] });
  child.on('error', () => {});
  child.unref();
  fs.closeSync(log);
  return { pid: child.pid, stamp: processStamp(child.pid) };
}

async function start(options) {
  const python = findPython();
  const playwright = findPlaywright();
  const id = `${new Date().toISOString().replace(/[-:]/g, '').slice(0, 15)}-${randomBytes(2).toString('hex')}`;
  const dir = runDir(id);
  const scratch = path.join(dir, 'scratch');
  const evidence = path.join(dir, 'evidence');
  const inputs = path.join(scratch, 'inputs');
  for (const item of [evidence, inputs, path.join(scratch, 'tmp')]) fs.mkdirSync(item, { recursive: true });

  const port = await freePort();
  const env = Object.fromEntries(Object.entries(process.env)
    .filter(([key]) => !/^(EINVOICE_|KOSIT_|MAX_|HOST$|PORT$|PYTHONPATH$)/.test(key)));
  Object.assign(env, borrowedKosit(), { TMPDIR: path.join(scratch, 'tmp'), PYTHONUNBUFFERED: '1' });
  if (options['no-kosit']) env.KOSIT_ENABLED = 'false';
  const state = {
    run: id, root: ROOT, port, base: `http://127.0.0.1:${port}`, evidence, scratch, inputs,
    kosit: !options['no-kosit'], app_hash: appHash(), overrides: options.set,
  };
  if (options['api-token']) {
    state.api_token_file = path.join(scratch, 'api-token');
    state.browser_token = randomBytes(32).toString('base64url');
    const token = randomBytes(32).toString('base64url');
    fs.writeFileSync(state.api_token_file, token, { mode: 0o600 });
    Object.assign(env, { EINVOICE_API_TOKEN: token, EINVOICE_DESKTOP_TOKEN: state.browser_token, EINVOICE_DESKTOP_PORT: String(port) });
  }
  for (const pair of options.set) {
    const [key, ...rest] = pair.split('=');
    if (!rest.length) fail(`--set expects KEY=VALUE, got ${pair}`);
    env[key] = rest.join('=');
  }
  const save = () => fs.writeFileSync(statePath(id), JSON.stringify(state, null, 2), { mode: 0o600 });
  save();

  try {
    const made = run(python, [path.join(SCRIPT_DIR, 'make_inputs.py'), inputs]);
    if (made.status !== 0) fail(`make_inputs.py failed: ${made.stderr}`);
    state.server = launch(python, ['-m', 'app', '--host', '127.0.0.1', '--port', String(port)], path.join(evidence, 'server.log'), env);
    save();
    const health = await waitFor(async () => {
      if (!isOurs(state.server)) return { dead: true };
      return getJson(`${state.base}/api/health`);
    }, 40, 'server did not become healthy within 40 s, see server.log');
    if (health.dead) fail(`server exited during startup:\n${fs.readFileSync(path.join(evidence, 'server.log'), 'utf8').slice(-2000)}`);

    const profile = path.join(scratch, 'profile');
    state.browser = launch(playwright.chromium.executablePath(), [
      '--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--window-size=1280,900',
      '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-component-update',
      '--disable-sync', '--use-mock-keychain', '--password-store=basic', 'about:blank',
    ], path.join(scratch, 'browser.log'));
    save();
    state.cdp = await waitFor(() => {
      const [cdpPort] = fs.readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n');
      return cdpPort && `http://127.0.0.1:${cdpPort}`;
    }, 20, 'browser did not open its debug port');
    save();
    fs.writeFileSync(path.join(evidence, 'run.json'), `${JSON.stringify({
      run: id, started: new Date().toISOString(), version: health.version, app_sha256: state.app_hash,
      commit: run('git', ['rev-parse', 'HEAD']).stdout.trim(),
      uncommitted: run('git', ['status', '--porcelain', '--', 'app']).stdout.split('\n').filter(Boolean),
      kosit: health.kosit, api_token: Boolean(options['api-token']), overrides: options.set, playwright: playwright.version,
    }, null, 2)}\n`);
    await withPage(state, (page) => openStart(state, page));
  } catch (error) {
    await stop(state);
    throw new Failure(`start failed, instance removed, log kept in ${evidence}\n${error.message}`);
  }
  console.log(`run=${id}\nbase=${state.base}\nevidence=${evidence}\ninputs=${inputs}`);
}

async function doctor(state) {
  let bad = 0;
  const check = async (label, probe) => {
    let ok = false; let note = '';
    try { [ok, note] = await probe(); } catch (error) { note = error.message; }
    if (!ok) bad += 1;
    console.log(`${ok ? 'ok  ' : 'FAIL'} ${label}: ${note}`);
  };
  let health = {};
  await check('server process', async () => [isOurs(state.server), `pid ${state.server?.pid}`]);
  await check('port owner', async () => {
    const pids = run('lsof', ['-nP', '-t', `-iTCP:${state.port}`, '-sTCP:LISTEN']).stdout.split('\n').filter(Boolean);
    return [pids.length === 1 && Number(pids[0]) === state.server?.pid, `${state.port} is held by ${pids.join(', ') || 'nobody'}`];
  });
  await check('version', async () => {
    health = await getJson(`${state.base}/api/health`);
    const expected = fs.readFileSync(path.join(ROOT, 'VERSION'), 'utf8').trim();
    return [health.version === expected && health.analysis_schema_version === 2, `served ${health.version}, checkout ${expected}, schema ${health.analysis_schema_version}`];
  });
  await check('source freshness', async () => {
    const same = appHash() === state.app_hash;
    return [same, same ? 'app/ unchanged since start' : 'app/ changed since start, stop and start again'];
  });
  await check('KoSIT', async () => {
    const { configured, xrechnung_configured: xr, facturx_extended_configured: fx } = health.kosit;
    const note = `configured=${configured} xrechnung=${xr} facturx_extended=${fx}`;
    return state.kosit ? [configured && xr && fx, note] : [!configured, `${note} (started with --no-kosit)`];
  });
  await check('access', async () => {
    const status = async (headers) => (await fetch(`${state.base}/api/examples/cii`, { headers })).status;
    if (!state.api_token_file) return [await status({}) === 200, 'open instance, no token'];
    const token = fs.readFileSync(state.api_token_file, 'utf8');
    const pair = [await status({}), await status({ authorization: `Bearer ${token}` })];
    return [pair[0] === 403 && pair[1] === 200, `without token ${pair[0]}, with token ${pair[1]}`];
  });
  await check('browser', async () => [isOurs(state.browser), (await getJson(`${state.cdp}/json/version`)).Browser]);
  if (bad) fail(`${bad} check(s) failed: do not drive this instance`);
}

async function terminate(proc) {
  if (!isOurs(proc)) return;
  const signal = (name) => { try { process.kill(-proc.pid, name); } catch { /* already gone */ } };
  signal('SIGTERM');
  for (let i = 0; i < 50 && isOurs(proc); i += 1) await sleep(100);
  if (isOurs(proc)) { signal('SIGKILL'); await sleep(300); }
  if (isOurs(proc)) fail(`process ${proc.pid} did not stop`);
}

async function stop(state) {
  await terminate(state.browser);
  await terminate(state.server);
  const log = path.join(state.evidence, 'server.log');
  if (state.browser_token && fs.existsSync(log)) {
    fs.writeFileSync(log, fs.readFileSync(log, 'utf8').replaceAll(state.browser_token, '<redacted>'));
  }
  fs.rmSync(state.scratch, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}

function leftovers(state) {
  const files = fs.readdirSync(path.join(state.scratch, 'tmp'), { recursive: true });
  record(state, { command: 'leftovers', files });
  if (files.length) fail(`server left files behind: ${files.join(', ')}`);
  console.log('ok: the private temp directory of the server is empty');
}

function printEnv(state) {
  const values = { RUN: state.run, BASE: state.base, EVIDENCE: state.evidence, INPUTS: state.inputs, API_TOKEN_FILE: state.api_token_file };
  for (const [key, value] of Object.entries(values)) if (value) console.log(`${key}='${value.replaceAll("'", "'\\''")}'`);
}

// --- browser ---------------------------------------------------------------

async function withPage(state, action) {
  const browser = await findPlaywright().chromium.connectOverCDP(state.cdp);
  const problems = [];
  const dismissed = [];
  try {
    const context = browser.contexts()[0];
    const page = context.pages()[0] || await context.newPage();
    page.setDefaultTimeout(10_000);
    const allowed = (url) => /^(blob:|data:|about:)/.test(url) || url.startsWith(`${state.base}/`);
    context.on('request', (request) => { if (!allowed(request.url())) problems.push(`request outside the app: ${request.url()}`); });
    page.on('pageerror', (error) => problems.push(`page error: ${error.message}`));
    // The app reports failed downloads and prints through window.alert().
    page.on('dialog', (dialog) => { problems.push(`${dialog.type()}: ${dialog.message()}`); dismissed.push(dialog.dismiss().catch(() => {})); });
    const result = await action(page, context);
    if (problems.length) fail(problems.join('\n'));
    return result;
  } catch (error) {
    throw problems.length && !(error instanceof Failure) ? new Failure(`${problems.join('\n')}\n${error.message}`) : error;
  } finally {
    await Promise.all(dismissed); // an open dialog would block every later command
    await browser.close();
  }
}

async function openStart(state, page, appPath) {
  if (appPath) {
    if (!appPath.startsWith('/')) fail('open expects a path such as /api/docs');
    await page.goto(`${state.base}${appPath}`);
    return `open: ${await page.title()}`;
  }
  const target = state.browser_token
    ? `${state.base}/desktop/bootstrap?token=${encodeURIComponent(state.browser_token)}` : `${state.base}/`;
  await page.goto(target);
  await page.locator('#drop-zone').waitFor({ state: 'visible' });
  return `open: ${await page.title()}`;
}

function locate(page, options, fallback) {
  if (options.id) return page.locator(`[id="${options.id}"]`);
  if (options.css) return page.locator(options.css);
  if (options.role) return page.getByRole(options.role, { name: options.name, exact: !options.partial });
  return fallback ? page.locator(fallback) : fail('locator needed: --id, --role/--name or --css');
}

const analysisRequest = (page) => page.waitForRequest((request) => new URL(request.url()).pathname === '/api/analyze');

// "error" is an outcome of the app, not of the tool: the recipe decides which one it expects.
async function outcome(page, analysis) {
  // The app clears the previous result state before it sends this request.
  await analysis;
  await page.waitForFunction(() => document.querySelector('#progress')?.hidden
    && (!document.querySelector('#result-view').hidden || !document.querySelector('#error-box').hidden), null, { timeout: 120_000 });
  if (await page.locator('#error-box').isVisible()) return `error: ${await page.locator('#error-box').innerText()}`;
  const read = (id) => page.locator(`#${id}`).innerText();
  return `result: ${await read('document-title')} | ${await read('status-badge')} | ${await read('payable-total')}`;
}

async function upload(page, options) {
  const file = path.resolve(options._[0] || fail('upload needs a file'));
  const data = fs.readFileSync(file);
  const zone = page.locator('#drop-zone');
  await zone.waitFor({ state: 'visible' });
  const via = options.via || 'click';
  const keys = { enter: 'Enter', space: 'Space' };
  if (!['click', 'drop', ...Object.keys(keys)].includes(via)) fail('--via must be click, enter, space or drop');
  const analysis = analysisRequest(page);
  analysis.catch(() => {});
  if (via === 'drop') {
    // Browsers offer no scripted OS drag, so the real drop handler gets a synthetic event with a real File.
    const transfer = await page.evaluateHandle(({ name, base64 }) => {
      const bytes = Uint8Array.from(atob(base64), (char) => char.charCodeAt(0));
      const result = new DataTransfer();
      result.items.add(new File([bytes], name));
      return result;
    }, { name: path.basename(file), base64: data.toString('base64') });
    for (const type of ['dragenter', 'dragover', 'drop']) await zone.dispatchEvent(type, { dataTransfer: transfer });
  } else {
    const chooser = page.waitForEvent('filechooser');
    if (via === 'click') await zone.click(); else { await zone.focus(); await page.keyboard.press(keys[via]); }
    await (await chooser).setFiles(file);
  }
  return `${await outcome(page, analysis)}\ninput: ${path.basename(file)} ${data.length} bytes sha256 ${sha256(data)}`;
}

const normalize = (value) => value.replace(/[‐‑]/g, '-').replace(/­/g, '').replace(/\s+/g, ' ').trim().toLowerCase();

async function expectText(page, options) {
  const wanted = normalize(options.text || fail('expect needs --text'));
  const target = locate(page, options, 'body');
  const deadline = Date.now() + 5000;
  for (;;) {
    const visible = await target.first().isVisible();
    const seen = visible ? normalize((await target.allInnerTexts()).join(' ')) : '';
    // A hidden or missing target never counts as proof that a text is gone.
    if (visible && seen.includes(wanted) !== Boolean(options.gone)) return `ok: "${options.text}" is ${options.gone ? 'absent' : 'visible'}`;
    if (Date.now() > deadline) return fail(visible ? `"${options.text}" is ${options.gone ? 'still visible' : 'not visible'}; target shows: ${seen.slice(0, 400)}` : 'target is not visible, open its tab or view first');
    await sleep(150);
  }
}

async function shot(state, page, name) {
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
  await page.screenshot({ path: evidenceFile(state, `${name}.png`), fullPage: true });
  fs.writeFileSync(evidenceFile(state, `${name}.aria.yml`), `${await page.locator('body').ariaSnapshot()}\n`);
  return `saved ${name}.png and ${name}.aria.yml`;
}

// The app reports a failed export in an alert box. Without this the command would wait for the full timeout.
function orAlert(page, event) {
  const alerted = page.waitForEvent('dialog', { timeout: 0 }).then((dialog) => fail(`${dialog.type()}: ${dialog.message()}`));
  const first = Promise.race([event, alerted]);
  first.catch(() => {}); // may reject while the click is still pending, the caller awaits it afterwards
  return first;
}

async function printReport(state, page, options) {
  const base = options.as || fail('print needs --as');
  const opened = orAlert(page, page.waitForEvent('popup'));
  await page.getByRole('button', { name: 'Drucken / PDF', exact: true }).click();
  const popup = await opened;
  await orAlert(page, popup.waitForURL(/^blob:/, { timeout: 120_000 }));
  await popup.waitForLoadState('load');
  fs.writeFileSync(evidenceFile(state, `${base}.txt`), await popup.locator('body').innerText());
  await popup.screenshot({ path: evidenceFile(state, `${base}.png`), fullPage: true });
  await popup.pdf({ path: evidenceFile(state, `${base}.pdf`), preferCSSPageSize: true });
  const title = await popup.title();
  await popup.close();
  return `print window: ${title}; saved ${base}.txt, ${base}.png, ${base}.pdf`;
}

async function download(state, page, options) {
  const target = evidenceFile(state, options.as);
  const started = orAlert(page, page.waitForEvent('download', { timeout: 120_000 }));
  await locate(page, options).click();
  const item = await started;
  await item.saveAs(target);
  const data = fs.readFileSync(target);
  return `download: ${item.suggestedFilename()} -> ${options.as} ${data.length} bytes sha256 ${sha256(data)}`;
}

const BROWSER = {
  open: (state, page, options) => openStart(state, page, options._[0]),
  upload: (state, page, options) => upload(page, options),
  example: async (state, page, options) => {
    const name = { cii: 'CII-Beispiel', ubl: 'UBL-Beispiel' }[options._[0]] || fail('example cii|ubl');
    const analysis = analysisRequest(page);
    analysis.catch(() => {});
    await page.getByRole('button', { name, exact: true }).click();
    return outcome(page, analysis);
  },
  tab: async (state, page, options) => {
    const panel = `${options._[0]}-panel`;
    await page.locator(`[data-tab="${panel}"]`).click();
    await page.locator(`#${panel}`).waitFor({ state: 'visible' });
    return `tab: ${panel}`;
  },
  click: async (state, page, options) => { await locate(page, options).click(); return 'clicked'; },
  fill: async (state, page, options) => { await locate(page, options).fill(options.value ?? fail('fill needs --value')); return 'filled'; },
  check: async (state, page, options) => { await locate(page, options).check(); return 'checked'; },
  uncheck: async (state, page, options) => { await locate(page, options).uncheck(); return 'unchecked'; },
  press: async (state, page, options) => { await page.keyboard.press(options._[0] || fail('press needs a key')); return `pressed ${options._[0]}`; },
  text: async (state, page, options) => {
    const target = locate(page, options, 'main').filter({ visible: true });
    // innerText of a hidden element is its raw source text and proves nothing.
    if (!await target.count()) fail('target is not visible, open its tab or view first');
    const value = (await target.allInnerTexts()).join('\n');
    if (options.as) fs.writeFileSync(evidenceFile(state, options.as), `${value}\n`);
    return value;
  },
  expect: (state, page, options) => expectText(page, options),
  shot: (state, page, options) => shot(state, page, options._[0] || fail('shot needs a name')),
  print: printReport,
  download,
};

// --- entry -----------------------------------------------------------------

async function main() {
  const [command, ...rest] = process.argv.slice(2);
  if (!command || command === 'help' || command === '--help') { console.log(HELP); return; }
  const options = parseArgs(rest);
  if (command === 'start') { await start(options); return; }
  if (command === 'list') {
    for (const id of allRuns()) { const s = readState(id); console.log(`${id} ${s ? (isOurs(s.server) ? `live ${s.base}` : 'dead, run stop') : 'stopped'}`); }
    return;
  }
  const state = selectRun(options);
  if (command === 'doctor') await doctor(state);
  else if (command === 'env') printEnv(state);
  else if (command === 'leftovers') leftovers(state);
  else if (command === 'stop') { await stop(state); console.log(`stopped ${state.run}, evidence kept in ${state.evidence}`); }
  else if (Object.hasOwn(BROWSER, command)) {
    if (!isOurs(state.server) || !isOurs(state.browser)) fail('server or browser of this run is gone, run doctor');
    const { run: _run, set: _set, _: args, ...named } = options;
    try {
      const result = await withPage(state, (page) => BROWSER[command](state, page, options));
      record(state, { command, args, ...named, ok: true, result: String(result).slice(0, 2000) });
      console.log(result);
    } catch (error) {
      record(state, { command, args, ...named, ok: false, result: error.message });
      throw error;
    }
  } else fail(`unknown command ${command}\n\n${HELP}`);
}

main().then(() => process.exit(0), (error) => {
  console.error(`FAILED: ${error instanceof Failure ? error.message : error.stack}`);
  process.exit(1);
});
