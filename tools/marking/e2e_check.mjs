// Headless-Chrome end-to-end check of review_template.html (used by tests and for screenshots).
// usage: node e2e_check.mjs <chrome> <index.html> [screenshot.png ...]
import { spawn } from 'node:child_process';
import fs from 'node:fs';
const [chrome, page, ...shots] = process.argv.slice(2);
const port = 9300 + Math.floor(Math.random() * 500);
const prof = fs.mkdtempSync('/tmp/mark-e2e-');
const proc = spawn(chrome, ['--headless=new', '--no-sandbox', '--disable-gpu', '--allow-file-access-from-files',
  '--autoplay-policy=no-user-gesture-required', `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`,
  '--window-size=1500,1250', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let targets;
for (let i = 0; i < 60; i++) { try { targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json(); if (targets.length) break; } catch (e) {} await sleep(250); }
const ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let id = 0; const pend = new Map(); const errors = [];
ws.addEventListener('message', m => { const d = JSON.parse(m.data);
  if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); }
  if (d.method === 'Runtime.exceptionThrown') errors.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text); });
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expr => { const r = await send('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true }); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails)); return r.result.result.value; };
const key = k => ev(`document.dispatchEvent(new KeyboardEvent('keydown',{key:${JSON.stringify(k.key || k)},shiftKey:${!!k.shift},bubbles:true}))`);
await send('Runtime.enable'); await send('Page.enable');
await send('Page.navigate', { url: 'file://' + page });
await sleep(2500);
const out = { checks: {} };
const ok = (n, c) => { out.checks[n] = !!c; };
const S = () => ev('JSON.stringify(window.__marking.S)').then(JSON.parse);
let s = await S();
ok('has_ads', s.ads.length >= 2);
ok('pending_unconfirmed', s.ads[0].status === 'pending' && !s.ads[0].conf.start);
const st0 = s.ads[0].start;
await key('ArrowRight'); s = await S();
ok('nudge_0.1', Math.abs(s.ads[0].start - (st0 + 0.1)) < 0.011 && s.ads[0].conf.start);
await key({ key: 'ArrowLeft', shift: true }); s = await S();
ok('nudge_shift_0.5', Math.abs(s.ads[0].start - (st0 - 0.4)) < 0.011);
await key(','); s = await S(); ok('nudge_0.02', Math.abs(s.ads[0].start - (st0 - 0.42)) < 0.011);
const before = s.ads[0].start; await key('n'); s = await S(); ok('next_candidate', s.ads[0].start > before);
await key('p'); s = await S(); ok('prev_candidate_returns', s.ads[0].start <= before + 0.011);
await key('u'); await key('u'); s = await S(); ok('undo', s.ads[0].start >= before - 0.5);
await ev(`document.getElementById('pAcross').click()`);
const ct = await ev('document.getElementById("aud").currentTime'); s = await S();
ok('play_across_seeks', Math.abs(ct - (s.ads[0].start - 3)) < 2.0);
await key('k');
await key('h'); await key('Enter'); s = await S(); ok('side_end_after_start', s.side === 'end');
await key('Enter'); s = await S(); ok('accepted_and_advanced', s.ads[0].status === 'accepted' && s.sel === 1 && s.ads[0].type === 'host-read');
await key('3'); s = await S(); ok('uncertainty', s.ads[1].unc.start === 0.5);
await key('x'); s = await S(); ok('reject', s.ads[1].status === 'rejected');
await ev(`document.getElementById('btnAdd').click()`); s = await S(); ok('add_missed', s.ads.some(a => a.source === 'manual'));
const ex = JSON.parse(await ev('JSON.stringify(window.__marking.buildExport(window.__marking.S, window.__marking.data))'));
const key0 = Object.keys(ex.generic)[0];
ok('export_generic', ex.generic[key0].ads.length >= 1 && ex.generic[key0].ads[0].length === 3);
ok('export_mapped_fields', ex.mapped[key0][0].kind === 'host_read' && 'boundary_uncertainty_s' in ex.mapped[key0][0] && ex.mapped[key0][0].owner.length === 2);
ok('export_rejected_listed', ex.rejected_proposals.length === 1);
ok('no_js_errors', errors.length === 0);
out.errors = errors;
for (const p of shots) {
  const [file, hash] = p.split('#');
  if (hash) {
    const [h, keys] = hash.split('&keys=');
    await ev('localStorage.clear()'); await send('Page.navigate', { url: 'file://' + page + '#' + h }); await ev('location.reload()'); await sleep(2000);
    for (const k of (keys ? keys.split('|') : [])) { await key(k); await sleep(80); }
  }
  const r = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(file, Buffer.from(r.result.data, 'base64'));
}
console.log(JSON.stringify(out));
ws.close(); proc.kill('SIGKILL'); try { fs.rmSync(prof, { recursive: true, force: true }); } catch (e) {}
process.exit(0);
