/* Per-request CSP for the HTML pages.
 *
 * Google's AdSense CSP guidance only supports a strict, nonce-based
 * 'strict-dynamic' policy (host allowlists for ad scripts are not supported
 * long-term). The generated HTML is static, so this middleware adds a fresh
 * nonce to every <script> tag and sets the Content-Security-Policy header on
 * every HTML response. Non-HTML responses (assets, data, API) pass through.
 *
 * The AdSense snippet is the only ad code on the page; the app's own scripts
 * and its dynamically inserted data chunks inherit trust from their nonce.
 */
const NONCE_LENGTH = 16;
const LANG_COOKIE = "starscope_lang";
const CHINESE_SPEAKING_COUNTRIES = new Set(["CN", "HK", "MO", "TW"]);
const CHINESE_PATHS = new Set(["/", "/index.html", "/catalogue", "/catalogue.html", "/privacy", "/privacy.html"]);
const CHINESE_PREFIXES = ["/tags/", "/weekly/", "/p/"];

function cookieValue(request, name) {
  const raw = request.headers.get("cookie") || "";
  for (const part of raw.split(";")) {
    const at = part.indexOf("=");
    if (at > 0 && part.slice(0, at).trim() === name) return part.slice(at + 1).trim();
  }
  return "";
}

function acceptLanguagePreference(header) {
  const choices = String(header || "").split(",").map((part, index) => {
    const pieces = part.trim().split(";");
    const tag = pieces[0].trim().toLowerCase();
    let q = 1;
    for (const p of pieces.slice(1)) {
      const m = p.trim().match(/^q=([0-9.]+)$/);
      if (m) q = Number(m[1]);
    }
    return { tag, q: Number.isFinite(q) ? q : 0, index };
  }).filter((x) => x.tag && x.q > 0).sort((a, b) => b.q - a.q || a.index - b.index);
  for (const { tag } of choices) {
    if (tag === "zh" || tag.startsWith("zh-")) return "zh";
    // A visitor whose browser asks for another language gets the English
    // edition, not a Chinese document they may not be able to read.
    if (/^[a-z]{2,3}(?:-|$)/.test(tag) && tag !== "*") return "en";
  }
  return "en";
}

function geographicLanguage(request) {
  const cookie = cookieValue(request, LANG_COOKIE);
  if (cookie === "zh" || cookie === "en") return cookie;
  const country = String(request.headers.get("cf-ipcountry") || "").toUpperCase();
  if (CHINESE_SPEAKING_COUNTRIES.has(country)) return "zh";
  if (/^[A-Z]{2}$/.test(country) && country !== "XX") return "en";
  // Unknown country (local preview, Tor, some privacy proxies): use the
  // browser's stated preference. This keeps previews predictable.
  return acceptLanguagePreference(request.headers.get("accept-language"));
}

function englishCounterpart(pathname) {
  if (pathname === "/" || pathname === "/index.html") return "/en/";
  if (pathname === "/catalogue" || pathname === "/catalogue.html") return "/en/catalogue";
  if (pathname === "/privacy" || pathname === "/privacy.html") return "/en/privacy";
  if (CHINESE_PATHS.has(pathname) || CHINESE_PREFIXES.some((p) => pathname.startsWith(p))) return "/en" + pathname;
  return "";
}

function chineseCounterpart(pathname) {
  if (pathname === "/en" || pathname === "/en/" || pathname === "/en/index.html") return "/";
  if (pathname === "/en/about" || pathname === "/en/about/") return "/";
  if (pathname === "/en/catalogue" || pathname === "/en/catalogue/" || pathname === "/en/catalogue.html") return "/catalogue";
  if (pathname === "/en/privacy" || pathname === "/en/privacy/" || pathname === "/en/privacy.html") return "/privacy";
  if (!pathname.startsWith("/en/")) return "";
  // Feeds, assets and files are not language-routed.
  if (/\.[a-z0-9]+$/i.test(pathname)) return "";
  if (pathname.startsWith("/en/tags/") || pathname.startsWith("/en/weekly/") || pathname.startsWith("/en/p/")) {
    return pathname.slice(3);
  }
  return "";
}

function redirect(location, extraHeaders = {}) {
  const headers = new Headers(extraHeaders);
  headers.set("Location", location);
  headers.set("Cache-Control", "private, no-store");
  headers.set("Vary", "cf-ipcountry, Accept-Language, Cookie");
  return new Response(null, { status: 302, headers });
}

function languageRedirect(request, url) {
  const explicit = (url.searchParams.get("lang") || "").toLowerCase();
  if (explicit === "zh" || explicit === "en") {
    const clean = new URL(url.href);
    clean.searchParams.delete("lang");
    const zh = chineseCounterpart(url.pathname);
    const en = englishCounterpart(url.pathname);
    let target = clean.pathname;
    if (explicit === "zh") target = zh || target;
    if (explicit === "en") target = en || (url.pathname.startsWith("/en") ? target : "/en/");
    const loc = target + clean.search + clean.hash;
    return redirect(loc, {
      "Set-Cookie": LANG_COOKIE + "=" + explicit + "; Path=/; Max-Age=31536000; SameSite=Lax; Secure",
    });
  }
  const preferred = geographicLanguage(request);
  const target = preferred === "en" ? englishCounterpart(url.pathname) : chineseCounterpart(url.pathname);
  if (target && target !== url.pathname) return redirect(target + url.search + url.hash);
  return null;
}

function makeNonce() {
  const bytes = new Uint8Array(NONCE_LENGTH);
  crypto.getRandomValues(bytes);
  let nonce = "";
  for (const b of bytes) nonce += b.toString(16).padStart(2, "0");
  return nonce;
}

function contentSecurityPolicy(nonce) {
  return [
    "default-src 'self'",
    "script-src 'nonce-" + nonce + "' 'unsafe-inline' 'unsafe-eval' 'strict-dynamic' https:",
    "style-src 'self' 'unsafe-inline' https:",
    "img-src 'self' data: blob: https:",
    "font-src 'self' data: https:",
    "connect-src 'self' https:",
    "frame-src https:",
    "media-src 'self' blob: https:",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'none'",
    "form-action 'none'",
  ].join("; ");
}

export async function onRequest(context) {
  const method = (context.request.method || "GET").toUpperCase();
  if (method === "GET" || method === "HEAD") {
    const routed = languageRedirect(context.request, new URL(context.request.url));
    if (routed) return routed;
  }
  const response = await context.next();
  const contentType = response.headers.get("content-type") || "";
  if (!contentType.toLowerCase().includes("text/html")) return response;

  const nonce = makeNonce();
  const html = await response.text();
  const body = html.replace(/<script\b(?![^>]*\bnonce=)/gi, '<script nonce="' + nonce + '"');

  const headers = new Headers(response.headers);
  headers.set("Content-Security-Policy", contentSecurityPolicy(nonce));
  headers.set("X-Content-Type-Options", "nosniff");
  headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
  headers.set("Permissions-Policy", "geolocation=(), microphone=(), camera=(), payment=()");
  headers.set("Cache-Control", "private, no-cache, must-revalidate");
  headers.delete("Content-Length");
  headers.delete("ETag");

  return new Response(body, { status: response.status, statusText: response.statusText, headers });
}
