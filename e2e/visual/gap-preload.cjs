// Preloaded into the web server of the gap measurement (NODE_OPTIONS=--require; test-only, never part of the app): writes every OUTGOING fetch of the server with its start and end (ms since the server started; the API and the Auth server alike),
// and the event loop's delay every 200 ms (perf_hooks.monitorEventLoopDelay), into GAP_OUT. Time here is performance.now(): the lane's fake clock only replaces Date.
const { performance, monitorEventLoopDelay } = require("node:perf_hooks");
const fs = require("node:fs");
const out = process.env.GAP_OUT;
if (out) {
  const log = [];
  const series = [];
  const real = globalThis.fetch;
  globalThis.fetch = async function (input, init) {
    const raw = typeof input === "string" ? input : input instanceof URL ? input.href : (input && input.url) || String(input);
    const u = new URL(raw, "http://x.invalid");
    const row = { m: (init && init.method) || (input && input.method) || "GET", host: u.host, path: u.pathname.replace(/[0-9a-f]{8}-[0-9a-f-]{27}/gi, "<id>"), start: performance.now() };
    try {
      const r = await real.call(this, input, init);
      row.end = performance.now();
      row.status = r.status;
      log.push(row);
      return r;
    } catch (e) {
      row.end = performance.now();
      row.err = String(e && e.message);
      log.push(row);
      throw e;
    }
  };
  const h = monitorEventLoopDelay({ resolution: 5 });
  h.enable();
  setInterval(() => {
    series.push({ t: performance.now(), max: h.max / 1e6, p99: h.percentile(99) / 1e6 });
    h.reset();
  }, 200).unref();
  const flush = () => {
    try {
      fs.writeFileSync(`${out}/fetch.json`, JSON.stringify({ origin: performance.timeOrigin, log }));
      fs.writeFileSync(`${out}/eld.json`, JSON.stringify({ origin: performance.timeOrigin, series }));
    } catch {
      // the folder is gone
    }
  };
  setInterval(flush, 1000).unref();
  for (const sig of ["SIGTERM", "SIGINT"]) process.on(sig, () => (flush(), process.exit(0)));
}
