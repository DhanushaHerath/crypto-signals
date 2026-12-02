// PIN login for the whole site.
//
// DASHBOARD_PIN   the PIN (6 to 12 digits)
// SESSION_SECRET  random text used to sign the login cookie
// Without both, nothing is served.
//
// A short PIN can be guessed, so wrong tries are limited: 5 per address and 12 in
// total per 15 minutes. While locked, nobody can try again, but a browser that is
// already logged in keeps working.

const WINDOW_SECONDS = 15 * 60;
const IP_LIMIT = 5;
const GLOBAL_LIMIT = 12;
const SESSION_SECONDS = 30 * 24 * 60 * 60;
const PUBLIC_PATHS = new Set(["/login", "/login.js", "/style.css", "/theme.js"]);

const encoder = new TextEncoder();
const now = () => Math.floor(Date.now() / 1000);

async function digest(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(text)));
}

// Compare hashes so the time taken does not depend on how much matched.
async function same(a, b) {
  const [x, y] = await Promise.all([digest(a), digest(b)]);
  return x.reduce((diff, byte, i) => diff | (byte ^ y[i]), 0) === 0;
}

const hex = (bytes) => [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
const fromHex = (text) =>
  Uint8Array.from(text.match(/../g) ?? [], (pair) => Number.parseInt(pair, 16));

const signingKey = (secret) =>
  crypto.subtle.importKey("raw", encoder.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, [
    "sign",
    "verify",
  ]);

async function makeCookie(secret) {
  const expires = now() + SESSION_SECONDS;
  const signature = await crypto.subtle.sign(
    "HMAC", await signingKey(secret), encoder.encode(`session.${expires}`));
  return `${expires}.${hex(new Uint8Array(signature))}`;
}

async function validCookie(request, secret) {
  const cookie = (request.headers.get("Cookie") ?? "")
    .split(";").map((part) => part.trim()).find((part) => part.startsWith("session="));
  const [expires, signature] = (cookie?.slice(8) ?? "").split(".");
  if (!/^\d+$/.test(expires ?? "") || Number(expires) < now() || !/^[0-9a-f]{64}$/.test(signature ?? "")) {
    return false;
  }
  return crypto.subtle.verify(
    "HMAC", await signingKey(secret), fromHex(signature), encoder.encode(`session.${expires}`));
}

const setCookie = (value, maxAge) =>
  `session=${value}; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=${maxAge}`;

const reply = (data, status = 200, headers = {}) =>
  Response.json(data, { status, headers: { "Cache-Control": "no-store", ...headers } });

async function login(request, env) {
  let pin;
  try {
    pin = String((await request.json()).pin ?? "");
  } catch {
    return reply({ error: "invalid request" }, 400);
  }
  await env.DB.prepare(
    "CREATE TABLE IF NOT EXISTS login_failures (ip TEXT NOT NULL, at INTEGER NOT NULL)",
  ).run();
  const ip = request.headers.get("CF-Connecting-IP") ?? "unknown";
  const since = now() - WINDOW_SECONDS;
  await env.DB.prepare("DELETE FROM login_failures WHERE at < ?").bind(since).run();
  const { total, mine } = await env.DB.prepare(
    "SELECT count(*) AS total, coalesce(sum(ip = ?), 0) AS mine FROM login_failures",
  ).bind(ip).first();
  if (total >= GLOBAL_LIMIT || mine >= IP_LIMIT) {
    return reply(
      { error: "Too many wrong PINs. Wait 15 minutes." }, 429,
      { "Retry-After": String(WINDOW_SECONDS) });
  }

  if (!(await same(pin, env.DASHBOARD_PIN))) {
    await env.DB.prepare("INSERT INTO login_failures (ip, at) VALUES (?, ?)").bind(ip, now()).run();
    const left = Math.min(IP_LIMIT - mine, GLOBAL_LIMIT - total) - 1;
    return reply({ error: `Wrong PIN. ${left} tries left.` }, 401);
  }
  return reply({ ok: true }, 200, {
    "Set-Cookie": setCookie(await makeCookie(env.SESSION_SECRET), SESSION_SECONDS),
  });
}

export async function onRequest({ request, env, next }) {
  const { pathname, origin } = new URL(request.url);
  if (!/^\d{6,12}$/.test(env.DASHBOARD_PIN ?? "") || (env.SESSION_SECRET ?? "").length < 32) {
    return new Response("Set DASHBOARD_PIN (6 to 12 digits) and SESSION_SECRET (32+ characters).", {
      status: 503,
    });
  }

  // The cookie is sent automatically, so block writes started from other sites.
  if (request.method !== "GET" && request.method !== "HEAD") {
    if (request.headers.get("Origin") !== origin) {
      return new Response("Cross-site request blocked", { status: 403 });
    }
  }
  if (request.method === "POST" && pathname === "/api/login") return login(request, env);
  if (request.method === "POST" && pathname === "/api/logout") {
    return reply({ ok: true }, 200, { "Set-Cookie": setCookie("", 0) });
  }

  if (!PUBLIC_PATHS.has(pathname) && !(await validCookie(request, env.SESSION_SECRET))) {
    if (pathname.startsWith("/api/")) return reply({ error: "login required" }, 401);
    return new Response(null, { status: 302, headers: { Location: "/login", "Cache-Control": "no-store" } });
  }

  const response = await next();
  const result = new Response(response.body, response);
  result.headers.set("Cache-Control", "no-store");
  result.headers.set("X-Frame-Options", "DENY");
  result.headers.set("X-Content-Type-Options", "nosniff");
  result.headers.set("Referrer-Policy", "no-referrer");
  result.headers.set(
    "Content-Security-Policy",
    "default-src 'self'; connect-src 'self' https://data-api.binance.vision",
  );
  return result;
}
