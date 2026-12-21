/* Starscope — Cloudflare Pages Function: /api/events
 *
 * Aggregate, privacy-minimal product signals from the interactive radar:
 * outbound clicks to GitHub and clicks on the RSS subscribe link. Unlike
 * /api/errors, this endpoint stores NO raw records, page paths, user agents,
 * IP addresses or identifiers. Each accepted click increments one counter
 * for its event name and UTC day in the existing ERRORS_KV namespace.
 *
 * Counters are read-modify-write aggregates (approximate under simultaneous
 * writes), retained for 35 days. A storage problem never fails a click:
 * the beacon gets 204 and the console receives a one-line diagnostic.
 */

const MAX_BODY_BYTES = 1024;
const TTL_SECONDS = 35 * 24 * 60 * 60;
const EVENTS = ["github_out", "rss_click"];
const ALLOWED = new Set(EVENTS);

function sameOrigin(request) {
  const host = new URL(request.url).host;
  const origin = request.headers.get("origin");
  if (origin) {
    try { return new URL(origin).host === host; } catch (e) { return false; }
  }
  const referer = request.headers.get("referer");
  if (referer) {
    try { return new URL(referer).host === host; } catch (e) { return false; }
  }
  return false;
}

function jsonResponse(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}

function waitUntilOf(context) {
  const c = context || {};
  if (typeof c.waitUntil === "function") return c.waitUntil.bind(c);
  if (c.ctx && typeof c.ctx.waitUntil === "function") return c.ctx.waitUntil.bind(c.ctx);
  return null;
}

function dayKey(date) {
  return date.toISOString().slice(0, 10);
}

export async function onRequestPost(context) {
  const { request, env } = context;
  if (!sameOrigin(request)) return new Response(null, { status: 403 });
  const declared = Number(request.headers.get("content-length") || 0);
  if (declared > MAX_BODY_BYTES) return new Response(null, { status: 413 });
  let raw;
  try {
    const text = await request.text();
    if (text.length > MAX_BODY_BYTES) return new Response(null, { status: 413 });
    raw = JSON.parse(text);
  } catch (e) {
    return new Response(null, { status: 400 });
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return new Response(null, { status: 400 });
  }
  const event = raw.event;
  if (typeof event !== "string" || !ALLOWED.has(event)) {
    return new Response(null, { status: 400 });
  }

  const kv = env && env.ERRORS_KV;
  // The deploy probe uses {"event":"github_out","probe":true}: validate the
  // write path without changing real product counts.
  if (kv && raw.probe !== true) {
    const persist = (async () => {
      const key = "evt:" + dayKey(new Date()) + ":" + event;
      const current = parseInt(await kv.get(key), 10) || 0;
      await kv.put(key, String(current + 1), { expirationTtl: TTL_SECONDS });
    })().catch((e) => {
      console.log("starscope-event-kv-failed " + String((e && e.message) || e));
    });
    const waitUntil = waitUntilOf(context);
    if (waitUntil) waitUntil(persist);
    else await persist;
  }
  return new Response(null, { status: 204, headers: { "cache-control": "no-store" } });
}

export async function onRequestGet({ env }) {
  const kv = env && env.ERRORS_KV;
  if (!kv) return jsonResponse({ enabled: false });
  const days = [];
  for (let i = 0; i < 7; i++) {
    days.push(dayKey(new Date(Date.now() - i * 86400000)));
  }
  const events = {};
  for (const event of EVENTS) {
    const values = await Promise.all(days.map((d) => kv.get("evt:" + d + ":" + event)));
    const daily = values.map((v) => parseInt(v, 10) || 0);
    events[event] = {
      today: daily[0],
      last7d: daily.reduce((sum, n) => sum + n, 0),
    };
  }
  return jsonResponse({ enabled: true, timezone: "UTC", retentionDays: 35, events: events });
}
