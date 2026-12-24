// Compares the web's calls (trace.mjs) with the API's routes (packages/contracts/api_routes.txt) and the exceptions (exceptions.json). Pure functions.

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const segments = (p) => p.replace(/^\/|\/$/g, "").split("/");

/** "POST /v1/x/{id:uuid}" lines -> routes. */
export const parseRoutes = (text) => text.split("\n").filter(Boolean).map((line) => ({ method: line.slice(0, line.indexOf(" ")), path: line.slice(line.indexOf(" ") + 1) }));

/** One segment of the web's path against one of the route's. "{x}" is a value nobody can know here; `a{x}.mp3` is a value with text around it. */
function fits(web, api) {
  const unknown = web.includes("{");
  const param = /^\{([^:}]+)(?::([^}]*))?\}$/.exec(api);
  if (param) {
    const [, name, takes] = param;
    if (unknown) return true;
    if (takes === "uuid" || (takes === undefined && name.endsWith("_id"))) return UUID.test(web); // a fixed word is never an id: `/lead-sources/export` is not `/lead-sources/{source_id}`
    if (takes === undefined) return true;
    if (takes === "int") return /^\d+$/.test(web);
    return takes.split("|").includes(web); // a closed list: a word that is not on it is refused by the API
  }
  if (!unknown) return web === api;
  // a value may meet a fixed word only when it has text around it (`{x}.pdf`): a whole unknown segment is an id, and an id is never the word "cancel"
  return web !== "{x}" && new RegExp(`^${web.split("{x}").map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join(".+")}$`).test(api);
}

export function matching(path, routes) {
  const web = segments(path);
  return routes.filter((r) => {
    const api = segments(r.path);
    return api.length === web.length && api.every((a, i) => fits(web[i], a));
  });
}

/** The routes that look most like a call without one: the most words in common ("queued-message" and "queued-messages" count as one word). */
export function nearest(call, routes, n = 3) {
  const words = segments(call.path).filter((s) => !s.includes("{") && s !== "v1");
  const has = (list, word) => list.some((s) => s === word || (s.length > 4 && word.length > 4 && (s.startsWith(word) || word.startsWith(s))));
  return routes
    .map((r) => {
      const own = segments(r.path).filter((s) => !s.startsWith("{") && s !== "v1");
      return { r, score: words.filter((w) => has(own, w)).length * 2 - own.filter((s) => !has(words, s)).length };
    })
    .filter((x) => x.score > 2)
    .sort((a, b) => b.score - a.score)
    .slice(0, n)
    .map((x) => `${x.r.method} ${x.r.path}`);
}

/** The value of each switch of a deploy/settings file ("NAME=value" lines). */
export const parseEnv = (text) => new Map(text.split("\n").flatMap((l) => (/^[A-Z][A-Z0-9_]*=/.test(l) ? [[l.slice(0, l.indexOf("=")), l.slice(l.indexOf("=") + 1).trim()]] : [])));
const isOn = (v) => v !== undefined && !["", "0", "off", "false", "@ignore"].includes(v);

/**
 * The problems, as sentences (empty = everything is fine). An exception is `{ call: "POST /v1/...", why, flag? }`:
 *  - it is only for a call that has no route today: one that has a route again (or is gone from the web) must be removed;
 *  - with `flag`, the screen is off in production: the exception stops being good the moment that switch is turned on in deploy/settings/production/web.env.
 */
export function problems({ calls, routes, exceptions, env }) {
  const out = [];
  const allowed = new Map(exceptions.map((e) => [e.call, e]));
  if (allowed.size !== exceptions.length) out.push("exceptions.json names the same call twice");
  for (const e of exceptions) if (typeof e.why !== "string" || e.why.trim().length < 10) out.push(`exceptions.json: ${e.call} has no reason ("why")`);
  const unmatched = new Set();
  for (const c of calls) {
    const same = matching(c.path, routes);
    if (same.some((r) => r.method === c.method)) continue;
    const call = `${c.method} ${c.path}`;
    unmatched.add(call);
    if (allowed.has(call)) continue;
    const near = same.length > 0 ? `the API has this path only as ${same.map((r) => r.method).join(", ")}` : `nearest routes: ${nearest(c, routes).join("  |  ") || "none"}`;
    out.push(`NO ROUTE  ${call}\n    called from ${c.from[0].slice(0, 3).join(" <- ")}\n    ${near}`);
  }
  for (const e of exceptions) {
    if (!unmatched.has(e.call)) out.push(`NOT NEEDED  exceptions.json: ${e.call} has a route now, or the web no longer calls it: remove the exception`);
    else if (e.flag && isOn(env.get(e.flag))) out.push(`BROKEN SCREEN SWITCHED ON  ${e.flag}=${env.get(e.flag)} in deploy/settings/production/web.env, but ${e.call} has no route in the API: build the route first`);
  }
  return out;
}
