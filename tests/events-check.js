#!/usr/bin/env node
/* Checks the aggregate /api/events sink and the monitor's allowlist. Uses
 * only Node built-ins and an in-memory KV stub; no network or account needed.
 * Run: node tests/events-check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const SRC = path.join(__dirname, '..', 'functions', 'api', 'events.js');
const MONITOR = path.join(__dirname, '..', 'src', 'monitor.js');
let passed = 0, failed = 0;
function check(ok, label) {
  if (ok) { passed++; console.log('  ok - ' + label); }
  else { failed++; console.log('  !! FAIL - ' + label); }
}
function makeKV() {
  const m = new Map();
  return {
    map: m,
    async get(k) { return m.has(k) ? m.get(k) : null; },
    async put(k, v, options) { m.set(k, String(v)); this.lastPut = options; },
  };
}

(async () => {
  const src = fs.readFileSync(SRC, 'utf8');
  const mod = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));
  check(typeof mod.onRequestPost === 'function' && typeof mod.onRequestGet === 'function',
    'events function exports POST and GET handlers');
  const BASE = 'https://starscope.top/api/events';
  const pending = [];
  const ctx = { waitUntil: (p) => pending.push(p) };
  let kv;
  const envOf = () => ({ ERRORS_KV: kv });
  const req = (body, headers = {}) => new Request(BASE, {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: 'https://starscope.top', ...headers },
    body: typeof body === 'string' ? body : JSON.stringify(body),
  });
  const run = (body, headers) => mod.onRequestPost({ request: req(body, headers), env: envOf(), ctx });

  kv = makeKV(); pending.length = 0;
  let res = await run({ event: 'github_out' });
  check(res.status === 204, 'valid GitHub click accepted with 204');
  await Promise.all(pending);
  const keys = [...kv.map.keys()];
  check(keys.length === 1 && /^evt:\d{4}-\d{2}-\d{2}:github_out$/.test(keys[0]),
    'one UTC-day aggregate counter is written');
  check(kv.map.get(keys[0]) === '1' && kv.lastPut && kv.lastPut.expirationTtl === 35 * 86400,
    'counter starts at one and has a 35-day retention');
  await run({ event: 'github_out' });
  await Promise.all(pending.splice(0));
  check(kv.map.get(keys[0]) === '2', 'repeat clicks increment the same aggregate');
  await run({ event: 'rss_click' });
  await Promise.all(pending.splice(0));

  kv = makeKV(); pending.length = 0;
  res = await run({ event: 'rss_click', page: '/secret', ua: 'private-agent', email: 'nope@example.test' });
  check(res.status === 204, 'extra fields do not invalidate an allowed event');
  await Promise.all(pending);
  check([...kv.map.keys()].every((k) => /^evt:\d{4}-\d{2}-\d{2}:rss_click$/.test(k))
        && !JSON.stringify([...kv.map.values()]).includes('secret'),
    'only event/day aggregate is stored; supplied metadata is discarded');

  kv = makeKV(); pending.length = 0;
  for (const bad of [{ event: 'password_copy' }, { event: '' }, { event: 123 }, [], null]) {
    res = await run(bad);
    check(res.status === 400, 'unknown or malformed event rejected: ' + JSON.stringify(bad));
  }
  res = await run('{broken');
  check(res.status === 400, 'invalid JSON rejected');
  res = await run({ event: 'github_out' }, { origin: 'https://evil.example' });
  check(res.status === 403, 'cross-origin signal rejected');
  res = await mod.onRequestPost({
    request: new Request(BASE, { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{"event":"github_out"}' }),
    env: envOf(), ctx,
  });
  check(res.status === 403, 'missing origin and referer rejected');
  res = await run('{"event":"github_out","padding":"' + 'x'.repeat(1100) + '"}');
  check(res.status === 413, 'oversized body rejected');
  res = await run({ event: 'github_out', probe: true });
  check(res.status === 204, 'deploy probe follows the valid write path');
  await Promise.all(pending.splice(0));
  check(kv.map.size === 0, 'rejected requests and probes leave counters unchanged');

  kv = makeKV(); pending.length = 0;
  await run({ event: 'github_out' }); await run({ event: 'github_out' });
  await run({ event: 'rss_click' }); await Promise.all(pending.splice(0));
  res = await mod.onRequestGet({ env: envOf() });
  let body = await res.json();
  check(res.status === 200 && body.enabled === true && body.timezone === 'UTC'
        && body.events.github_out.last7d === 2 && body.events.rss_click.last7d === 1
        && body.events.github_out.today === 2,
    'GET reports only aggregate totals for the two allowlisted events');
  body = await (await mod.onRequestGet({ env: {} })).json();
  check(body.enabled === false, 'GET degrades cleanly without a KV binding');

  // Client-side: execute the real monitor in a minimal browser stub.
  const monitorSrc = fs.readFileSync(MONITOR, 'utf8');
  const sent = [];
  let clickHandler = null;
  const doc = {
    addEventListener(type, fn, capture) { if (type === 'click' && capture) clickHandler = fn; },
    getElementById() { return null; },
  };
  const win = { __ERROR_REPORT_URL__: '/api/errors', addEventListener() {} };
  const sandbox = {
    window: win, document: doc, URL, Blob,
    location: { href: 'https://starscope.top/', origin: 'https://starscope.top', pathname: '/' },
    navigator: { sendBeacon(url, blob) { sent.push({ url, blob }); return true; } },
    fetch() { return Promise.resolve(); },
  };
  vm.runInNewContext(monitorSrc, sandbox);
  check(typeof win.STASCOPE_TRACK === 'function' && typeof clickHandler === 'function',
    'monitor installs the track hook and one delegated link listener');
  check(win.STASCOPE_TRACK('github_out') && sent.length === 1 && sent[0].url === '/api/events',
    'allowed GitHub event is beaconed to the same-origin aggregate endpoint');
  const github = await sent[0].blob.text();
  check(github === '{"event":"github_out"}', 'GitHub signal contains only the event name');
  check(win.STASCOPE_TRACK('page_with_email') === false && sent.length === 1,
    'unlisted client events are refused');
  clickHandler({ target: { tagName: 'A', href: 'https://github.com/owner/repo', parentNode: doc } });
  clickHandler({ target: { tagName: 'A', href: 'https://starscope.top/rss.xml', parentNode: doc } });
  clickHandler({ target: { tagName: 'A', href: 'https://example.org/post', parentNode: doc } });
  check(sent.length === 3 && JSON.parse(await sent[1].blob.text()).event === 'github_out'
        && JSON.parse(await sent[2].blob.text()).event === 'rss_click',
    'delegated clicks classify GitHub and RSS links and ignore unrelated links');
  sent.length = 0;
  sandbox.window.__ERROR_REPORT_URL__ = '';
  const off = { window: { __ERROR_REPORT_URL__: '', addEventListener() {} }, document: { addEventListener() {} },
    URL, Blob, location: sandbox.location, navigator: { sendBeacon() { sent.push(1); return true; } } };
  vm.runInNewContext(monitorSrc, off);
  check(off.window.STASCOPE_TRACK('github_out') === false && sent.length === 0,
    'offline/single-file configuration sends no analytics');

  console.log(failed ? `\nevents-check: ${failed} FAILED, ${passed} passed` : `\nevents-check: all ${passed} checks passed`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
