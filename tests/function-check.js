#!/usr/bin/env node
/* Verifies the Cloudflare Pages Function /api/errors (functions/api/errors.js)
 * without a Workers runtime: imports the module through a data: URL, then
 * exercises onRequestPost / onRequestGet with stubbed Request/env/context,
 * including the real Pages EventContext shape (top-level waitUntil).
 * Run: node tests/function-check.js
 */
'use strict';
const fs = require('fs');
const path = require('path');

const SRC = path.join(__dirname, '..', 'functions', 'api', 'errors.js');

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
    async put(k, v) { m.set(k, String(v)); },
  };
}

(async () => {
  if (!fs.existsSync(SRC)) {
    console.error('  !! FAIL - functions/api/errors.js missing');
    process.exit(1);
  }
  const src = fs.readFileSync(SRC, 'utf8');
  const mod = await import('data:text/javascript;base64,' + Buffer.from(src).toString('base64'));
  check(typeof mod.onRequestPost === 'function' && typeof mod.onRequestGet === 'function',
    'exports onRequestPost and onRequestGet');

  const BASE = 'https://starscope.top/api/errors';
  const pending = [];
  const ctx = { waitUntil: (p) => pending.push(p) };

  const req = (body, headers = {}) => new Request(BASE, {
    method: 'POST',
    headers: { 'content-type': 'application/json', origin: 'https://starscope.top', ...headers },
    body: typeof body === 'string' ? body : JSON.stringify(body),
  });
  const run = async (body, headers) => mod.onRequestPost({ request: req(body, headers), env: envOf(), ctx });

  let kv;
  const envOf = () => ({ ERRORS_KV: kv });

  // 1. valid error record -> 204, one KV entry + daily counter
  kv = makeKV();
  pending.length = 0;
  let res = await run({ type: 'error', message: 'boom', stack: 'at x', view: 'total', page: '/', ua: 'test', t: '2026-11-14T05:00:00.000Z' });
  check(res.status === 204, 'valid error beacon -> 204');
  await Promise.all(pending);
  const keys = [...kv.map.keys()];
  check(keys.filter(k => k.startsWith('err:')).length === 1, 'error record persisted to KV');
  check(kv.map.get('cnt:2026-11-14') === '1', 'daily counter incremented');

  // 2. long message clamped, unknown fields dropped
  kv = makeKV(); pending.length = 0;
  res = await run({ type: 'error', message: 'x'.repeat(5000), secret: 'nope', view: 'total' });
  await Promise.all(pending);
  const stored = JSON.parse(kv.map.get([...kv.map.keys()].find(k => k.startsWith('err:'))));
  check(stored.message.length <= 600, 'message clamped to 600 chars');
  check(!('secret' in stored), 'unknown fields dropped');

  // 3. cross-origin -> 403, nothing written
  kv = makeKV(); pending.length = 0;
  res = await run({ type: 'error', message: 'x' }, { origin: 'https://evil.example' });
  check(res.status === 403, 'cross-origin beacon rejected (403)');
  await Promise.all(pending);
  check(kv.map.size === 0, 'nothing stored for cross-origin beacon');

  // 4. missing origin+referer -> 403
  res = await mod.onRequestPost({
    request: new Request(BASE, { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{"type":"error","message":"x"}' }),
    env: envOf(), ctx,
  });
  check(res.status === 403, 'beacon without Origin/Referer rejected (403)');

  // 5. oversized body -> 413
  res = await run(JSON.stringify({ type: 'error', message: 'y'.repeat(9000) }));
  check(res.status === 413, 'body over 8 KiB rejected (413)');

  // 6. invalid JSON -> 400
  res = await run('not json at all');
  check(res.status === 400, 'invalid JSON rejected (400)');

  // 7. unknown type / event category -> 400
  res = await run({ type: 'telemetry', message: 'x' });
  check(res.status === 400, 'unknown record type rejected (400)');
  res = await run({ type: 'event', category: 'random' });
  check(res.status === 400, 'unknown event category rejected (400)');

  // 8. accepted event category -> 204
  kv = makeKV(); pending.length = 0;
  res = await run({ type: 'event', category: 'chunk-load-failed', detail: { chunk: 3 } });
  check(res.status === 204, 'known event category accepted (204)');
  await Promise.all(pending);
  check([...kv.map.keys()].some(k => k.startsWith('err:')), 'event record persisted');

  // 9. no KV binding -> still 204, no throw
  kv = undefined; pending.length = 0;
  res = await run({ type: 'error', message: 'graceful' });
  check(res.status === 204, 'missing KV binding degrades gracefully (204)');

  // 10. GET summary without KV
  res = await mod.onRequestGet({ env: {}, ctx });
  let body = await res.json();
  check(res.status === 200 && body.enabled === false, 'GET without KV -> {enabled:false}');

  // 11. GET summary with counters
  kv = makeKV();
  const today = new Date().toISOString().slice(0, 10);
  const yday = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
  await kv.put('cnt:' + today, '4');
  await kv.put('cnt:' + yday, '3');
  res = await mod.onRequestGet({ env: { ERRORS_KV: kv }, ctx });
  body = await res.json();
  check(body.enabled === true && body.last24h === 7 && body.last7d === 7,
    'GET aggregates last-24h and last-7d counters');
  check(res.headers.get('cache-control') === 'no-store', 'GET responses are no-store');

  // 12. Real Pages EventContext: waitUntil is top-level, there is NO nested
  //     ctx. Regression guard for the 500 that appeared once KV was bound.
  kv = makeKV(); pending.length = 0;
  res = await mod.onRequestPost({
    request: req({ type: 'error', message: 'real context' }),
    env: envOf(),
    waitUntil: (p) => pending.push(p),
  });
  check(res.status === 204, 'real Pages EventContext (top-level waitUntil) -> 204');
  await Promise.all(pending);
  check([...kv.map.keys()].some(k => k.startsWith('err:')), 'real context still persists to KV');

  // 13. Storage failure degrades to 204 instead of turning a beacon into a 500.
  kv = { get: async () => { throw new Error('kv down'); }, put: async () => { throw new Error('kv down'); } };
  pending.length = 0;
  res = await mod.onRequestPost({
    request: req({ type: 'error', message: 'failing kv' }),
    env: envOf(),
    waitUntil: (p) => pending.push(p),
  });
  check(res.status === 204, 'KV write failure does not 500 the beacon');
  await Promise.all(pending);

  // 14. CI probes exercise the write path without inflating public counters.
  kv = makeKV(); pending.length = 0;
  res = await run({ type: 'event', category: 'online', page: 'ci-probe' });
  await Promise.all(pending);
  check(res.status === 204, 'ci-probe beacon -> 204');
  check([...kv.map.keys()].some(k => k.startsWith('err:')), 'ci-probe still exercises KV write');
  check([...kv.map.keys()].every(k => !k.startsWith('cnt:')), 'ci-probe does not inflate daily counters');

  // 15. HTML middleware: per-request nonce + strict-dynamic CSP for AdSense.
  const mwPath = path.join(__dirname, '..', 'functions', '_middleware.js');
  const mwSrc = fs.readFileSync(mwPath, 'utf8');
  const mw = await import('data:text/javascript;base64,' + Buffer.from(mwSrc).toString('base64'));
  check(typeof mw.onRequest === 'function', 'middleware exports onRequest');
  const html = '<!doctype html><html><head><script>var a=1;</script>'
    + '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-1"></script>'
    + '</head><body><p>x</p></body></html>';
  const ctxFor = (ct, body = html, request = new Request('https://starscope.top/en/')) => ({
    request, next: async () => new Response(body, { headers: { 'content-type': ct } }),
  });
  res = await mw.onRequest(ctxFor('text/html; charset=utf-8'));
  const csp = res.headers.get('content-security-policy') || '';
  const nonce = (csp.match(/'nonce-([0-9a-f]+)'/) || [])[1] || '';
  const rendered = await res.text();
  check(nonce.length >= 32 && /'strict-dynamic'/.test(csp),
    'middleware sets a strict-dynamic CSP with a random nonce');
  check(rendered.includes('<script nonce="' + nonce + '">')
        && rendered.includes('<script nonce="' + nonce + '" async'),
    'every script tag receives the same nonce');
  check(/'unsafe-inline'/.test(csp) && /'unsafe-eval'/.test(csp),
    'CSP keeps the directives Google requires for AdSense');
  check(/frame-src https:/.test(csp) && /img-src[^;]*https:/.test(csp),
    'CSP permits ad iframes and creative images');
  const res2 = await mw.onRequest(ctxFor('text/html'));
  const rendered2 = await res2.text();
  const nonce2 = (rendered2.match(/nonce="([0-9a-f]+)"/) || [])[1] || '';
  check(nonce2 && nonce2 !== nonce, 'middleware emits a fresh nonce per response');
  const passthrough = await mw.onRequest(ctxFor('application/json', '{"ok":true}'));
  check(passthrough.headers.get('content-security-policy') === null
        && (await passthrough.text()) === '{"ok":true}',
    'non-HTML responses pass through untouched');
  check(fs.readFileSync(path.join(__dirname, '..', 'site', 'functions', '_middleware.js'), 'utf8') === mwSrc,
    'built site ships the same middleware');

  // 16. Locale routing happens before HTML generation. Country is the primary
  //     signal; explicit choice and Accept-Language cover the exceptions.
  const route = async (pathAndQuery, headers = {}, method = 'GET') => {
    let passed = false;
    const request = new Request('https://starscope.top' + pathAndQuery, { method, headers });
    const response = await mw.onRequest({
      request,
      next: async () => {
        passed = true;
        return new Response(method === 'HEAD' ? null : '<html><body>ok</body></html>', {
          status: 200, headers: { 'content-type': 'text/html; charset=utf-8' },
        });
      },
    });
    return { response, passed };
  };
  let routed = await route('/', { 'cf-ipcountry': 'US' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/' && !routed.passed,
    'United States visitor at / is redirected to English before rendering');
  check(/private, no-store/.test(routed.response.headers.get('cache-control') || '')
    && /cf-ipcountry/.test(routed.response.headers.get('vary') || ''),
    'locale redirects are private and vary by country, language and cookie');
  routed = await route('/?view=trending&cat=ai', { 'cf-ipcountry': 'DE' });
  check(routed.response.headers.get('location') === '/en/?view=trending&cat=ai', 'English redirect preserves query parameters');
  routed = await route('/catalogue?view=total&cat=ai', { 'cf-ipcountry': 'SG' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/catalogue?view=total&cat=ai',
    'overseas visitors following a Chinese editorial link reach its English mirror');
  for (const [source, target] of [['/en/tags/ai/', '/tags/ai/'], ['/en/weekly/2026-W52/', '/weekly/2026-W52/'],
    ['/en/p/codecrafters-io/build-your-own-x/', '/p/codecrafters-io/build-your-own-x/'], ['/en/catalogue', '/catalogue'],
    ['/en/privacy', '/privacy'], ['/en/about/', '/']]) {
    routed = await route(source, { 'cf-ipcountry': 'CN', 'accept-language': 'en-US' });
    check(routed.response.status === 302 && routed.response.headers.get('location') === target && !routed.passed,
      `mainland visitor is routed from ${source} to ${target}`);
  }
  for (const country of ['HK', 'MO', 'TW']) {
    routed = await route('/', { 'cf-ipcountry': country, 'accept-language': 'en-US' });
    check(routed.response.status === 200 && routed.passed && routed.response.headers.get('content-security-policy'),
      `${country} defaults to Chinese without a redirect loop`);
  }
  routed = await route('/', { 'cf-ipcountry': 'CN' });
  check(routed.response.status === 200 && routed.passed && routed.response.headers.get('content-security-policy'),
    'mainland visitor receives the Chinese application with CSP');
  routed = await route('/tags/ai/', { 'cf-ipcountry': 'CN' });
  check(routed.response.status === 200 && routed.passed, 'Chinese editorial pages stay on the Chinese edition in China');
  routed = await route('/tags/ai/?view=total', { 'cf-ipcountry': 'FR' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/tags/ai/?view=total',
    'overseas topic-page visitors get the English topic mirror');
  routed = await route('/en/', { 'cf-ipcountry': 'US' });
  check(routed.response.status === 200 && routed.passed, 'English visitors already on /en/ are not redirected again');
  routed = await route('/', { 'cf-ipcountry': 'US', cookie: 'theme=dark; starscope_lang=zh; foo=1' });
  check(routed.response.status === 200 && routed.passed, 'an explicit Chinese preference overrides a non-Chinese IP');
  routed = await route('/', { 'cf-ipcountry': 'CN', cookie: 'starscope_lang=en' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/',
    'an explicit English preference overrides a Chinese IP');
  routed = await route('/?lang=zh&view=total', { 'cf-ipcountry': 'US' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/?view=total'
    && /starscope_lang=zh; Path=\/; Max-Age=31536000; SameSite=Lax; Secure/.test(routed.response.headers.get('set-cookie') || ''),
    'explicit Chinese choice sets a secure long-lived preference and removes lang');
  routed = await route('/tags/ai/?lang=en&view=total', { 'cf-ipcountry': 'CN' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/tags/ai/?view=total'
    && /starscope_lang=en;/.test(routed.response.headers.get('set-cookie') || ''),
    'explicit English choice overrides Chinese IP and cookie, keeping other parameters');
  routed = await route('/en/', { cookie: 'starscope_lang=zh' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/', 'saved Chinese preference routes English URL to its Chinese mirror');
  routed = await route('/en/rss.xml', { 'cf-ipcountry': 'CN' });
  check(routed.response.status === 200 && routed.passed, 'RSS files are served without locale redirects');
  routed = await route('/robots.txt', { 'cf-ipcountry': 'US' });
  check(routed.response.status === 200 && routed.passed, 'crawler files are served without locale redirects');
  routed = await route('/', { 'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8' });
  check(routed.response.status === 200 && routed.passed, 'without a country header a Chinese browser gets Chinese');
  routed = await route('/', { 'accept-language': 'fr-FR,fr;q=0.9,en;q=0.8' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/', 'without a country header a non-Chinese browser gets English');
  routed = await route('/', { 'accept-language': 'zh;q=0.4,en;q=0.9' });
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/', 'Accept-Language quality values are honoured');
  routed = await route('/', { 'cf-ipcountry': 'XX', 'accept-language': 'zh-TW' });
  check(routed.response.status === 200 && routed.passed, 'unknown country falls back to browser language');
  routed = await route('/', { 'cf-ipcountry': 'US' }, 'POST');
  check(routed.response.status === 200 && routed.passed, 'non-GET requests are never redirected by locale routing');
  routed = await route('/', { 'cf-ipcountry': 'US' }, 'HEAD');
  check(routed.response.status === 302 && routed.response.headers.get('location') === '/en/', 'HEAD requests follow the same locale redirect');

  console.log(failed ? `\nfunction-check: ${failed} FAILED, ${passed} passed` : `\nfunction-check: all ${passed} checks passed`);
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
