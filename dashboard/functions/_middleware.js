// Password protection for the whole site, pages and API alike.
// Set the DASHBOARD_PASSWORD secret; without it nothing is served.

const MIN_LENGTH = 12;

async function digest(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}

// Compare hashes so the time taken does not depend on how much of the password matched.
async function same(a, b) {
  const [x, y] = await Promise.all([digest(a), digest(b)]);
  return x.reduce((diff, byte, i) => diff | (byte ^ y[i]), 0) === 0;
}

function givenPassword(request) {
  const header = request.headers.get("Authorization") || "";
  if (!header.startsWith("Basic ")) return null;
  try {
    const bytes = Uint8Array.from(atob(header.slice(6)), (c) => c.charCodeAt(0));
    const text = new TextDecoder().decode(bytes);
    const colon = text.indexOf(":");
    return colon < 0 ? null : text.slice(colon + 1); // any user name is accepted
  } catch {
    return null;
  }
}

export async function onRequest({ request, env, next }) {
  const expected = env.DASHBOARD_PASSWORD;
  if (!expected || expected.length < MIN_LENGTH) {
    return new Response(`Set DASHBOARD_PASSWORD (at least ${MIN_LENGTH} characters).`, {
      status: 503,
    });
  }
  const given = givenPassword(request);
  if (given === null || !(await same(given, expected))) {
    return new Response("Login required", {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="Crypto signals", charset="UTF-8"' },
    });
  }
  // The browser sends the password automatically, so block writes from other sites.
  if (request.method !== "GET" && request.method !== "HEAD") {
    if (request.headers.get("Origin") !== new URL(request.url).origin) {
      return new Response("Cross-site request blocked", { status: 403 });
    }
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
