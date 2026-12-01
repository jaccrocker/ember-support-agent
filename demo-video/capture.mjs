// Records the local live demo (Muse Ember) as screen clips plus an event log.
// Usage: node capture.mjs [scene ...]   scenes: landing concession bot_check limit ai_notice cua
import {chromium} from 'playwright';
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync, spawn} from 'node:child_process';

const BASE = process.env.DEMO_BASE || 'http://127.0.0.1:8791';
const OUT = path.resolve('public/clips');
const wanted = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const CURSOR = `(()=>{const d=document.createElement('div');d.style.cssText='position:fixed;z-index:999999;width:22px;height:22px;border-radius:50%;background:#ef6a3a55;border:2px solid #ef6a3a;pointer-events:none;left:-40px;top:-40px;transform:translate(-50%,-50%);transition:transform .08s';document.documentElement.appendChild(d);
addEventListener('mousemove',e=>{d.style.left=e.clientX+'px';d.style.top=e.clientY+'px'},true);
addEventListener('mousedown',()=>d.style.transform='translate(-50%,-50%) scale(.7)',true);
addEventListener('mouseup',()=>d.style.transform='translate(-50%,-50%) scale(1)',true);})()`;

async function scene(browser, name, run, viewport = {width: 1440, height: 900}) {
  if (wanted.length && !wanted.includes(name)) return;
  const dir = path.join(OUT, `_${name}`);
  fs.rmSync(dir, {recursive: true, force: true});
  const ctx = await browser.newContext({viewport, recordVideo: {dir, size: viewport}});
  await ctx.addInitScript(CURSOR);
  const page = await ctx.newPage();
  const t0 = Date.now();
  const log = [];
  const mark = (event, extra = {}) => log.push({event, ms: Date.now() - t0, ...extra});
  const helpers = {
    mark,
    async move(sel, {click = false} = {}) {
      const box = await page.locator(sel).first().boundingBox();
      await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, {steps: 40});
      if (click) { await sleep(350); await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2); mark('click', {sel}); }
    },
  };
  await run(page, helpers);
  await ctx.close();
  const vid = fs.readdirSync(dir).find(f => f.endsWith('.webm'));
  fs.renameSync(path.join(dir, vid), path.join(OUT, `${name}.webm`));
  fs.rmSync(dir, {recursive: true, force: true});
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify({t0, log}, null, 1));
  console.log(name, 'done', log.at(-1).ms, 'ms');
}

const browser = await chromium.launch({channel: 'chrome', headless: true});

await scene(browser, 'landing', async (page, h) => {
  await page.goto(BASE + '/');
  await sleep(2500);
  const total = await page.evaluate(() => document.documentElement.scrollHeight - innerHeight);
  const steps = 160;
  for (let i = 1; i <= steps; i++) { await page.evaluate(y => scrollTo(0, y), total * i / steps); await sleep(90); }
  h.mark('bottom');
  await sleep(1500);
  await page.evaluate(() => scrollTo({top: 0, behavior: 'smooth'}));
  await sleep(2200);
  await h.move('a[href="/demo"]', {click: true});
  await sleep(1200);
});

async function demoRun(page, h, kind, {approve = false} = {}) {
  await page.goto(BASE + '/demo');
  await sleep(2500);
  await h.move(`.scn[data-s="${kind}"]`, {click: true});
  const t = Date.now();
  if (approve) {
    await page.waitForSelector('#approval:not([hidden])', {state: 'visible', timeout: 90000});
    h.mark('approval_visible');
    await sleep(5000);
    await h.move('#yes', {click: true});
  }
  await page.waitForFunction(() => { const o = document.querySelector('#outcome'); return o && o.offsetParent !== null && o.textContent.trim().length > 20; }, null, {timeout: 120000});
  h.mark('outcome_visible', {runMs: Date.now() - t});
  await assertLive(page, kind);
  await sleep(6000);
}

// Fail the capture if the footage is not live Muse Ember or ended in the wrong state.
const EXPECT = {concession: 'resolved', bot_check: 'handed_to_user', limit: 'handed_to_user', ai_notice: 'handed_to_user'};
async function assertLive(page, kind) {
  const mode = (await page.locator('#mode').textContent()) || '';
  if (!/live/i.test(mode)) throw new Error(`capture is not live Muse Ember (planner label: ${mode.trim()})`);
  const outcome = (await page.locator('#outcome').textContent()) || '';
  const status = await page.evaluate(() => (document.querySelector('.step.end')?.textContent || '').split(':')[0].trim());
  if (EXPECT[kind] && status && status !== EXPECT[kind]) throw new Error(`${kind} ended as ${status}, expected ${EXPECT[kind]}: ${outcome}`);
}

await scene(browser, 'concession', (p, h) => demoRun(p, h, 'concession', {approve: true}));
await scene(browser, 'bot_check', (p, h) => demoRun(p, h, 'bot_check'));
await scene(browser, 'limit', (p, h) => demoRun(p, h, 'limit'));
await scene(browser, 'ai_notice', (p, h) => demoRun(p, h, 'ai_notice'));

// cua-driver scene: Ember works the Cartly chat open in a Chrome window; the steps page is recorded beside it.
// Needs a server started with: python3 -m ember_agent serve --port 8792 --cua [--live]
const CUA_BASE = process.env.DEMO_CUA_BASE || 'http://127.0.0.1:8792';
await scene(browser, 'cua', async (page, h) => {
  const frames = path.join(OUT, '_cua_frames'), stop = path.join(OUT, '_cua_stop');
  fs.rmSync(frames, {recursive: true, force: true}); fs.rmSync(stop, {force: true});
  execFileSync('bash', ['open_chat_window.sh', 'concession', 'cua' + Date.now().toString(36), CUA_BASE], {stdio: 'inherit'});
  await sleep(6000);
  const rec = spawn('python3', ['record_window.py', frames, 'Customer Service', stop], {stdio: 'inherit'});
  await sleep(1500);
  h.mark('recording_started', {epoch: Date.now()});
  await page.goto(CUA_BASE + '/demo?focus=steps');
  await sleep(2500);
  await h.move('.scn[data-s="concession"]', {click: true});
  await page.waitForSelector('#approval:not([hidden])', {state: 'visible', timeout: 120000});
  h.mark('approval_visible', {epoch: Date.now()});
  await sleep(5000);
  await h.move('#yes', {click: true});
  await page.waitForFunction(() => { const o = document.querySelector('#outcome'); return o && o.offsetParent !== null && o.textContent.trim().length > 20; }, null, {timeout: 120000});
  h.mark('outcome_visible', {epoch: Date.now()});
  await sleep(5000);
  fs.writeFileSync(stop, '1'); await new Promise(r => rec.on('exit', r));
}, {width: 760, height: 900});

await browser.close();
