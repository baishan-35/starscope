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
