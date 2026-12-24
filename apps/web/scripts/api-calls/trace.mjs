// Every call the web sends to the API, read from the source with the TypeScript compiler: { method, path, from[] }.
//
// It starts at each `fetch` (and `originFetch`), works out the address, and when a part of it is a parameter it goes UP to every caller of that function, until the path is known or is one
// whole segment ("{x}"). So `apiRequest(`${base(t)}/${id}/cancel`, ...)` three helpers deep still comes out as `POST /v1/tenants/{x}/queued-messages/{x}/cancel`. An address that does not begin
// with apiBaseUrl() is not a call to the API (the browser's calls to the web's own routes) and is left out.
// Nothing is run and nothing is imported by a page: it only reads files. About 5 s and 850 MB for the whole web.
import fs from "node:fs";
import path from "node:path";
import ts from "typescript";

const K = ts.SyntaxKind;
/** The functions whose answer is the API's address. */
const API_ADDRESS = new Set(["apiBaseUrl", "waitlistApiBase"]);
/** The shared senders: every call of one of their functions must be reached, else the trace is blind there and says so (`missed`). */
const SENDERS = /lib\/api\/(client|public-stream)\.ts$/;
const NOT_SENDING = new Set(["apiBaseUrl"]);
const SKIP_FILE = /\.(test|spec)\.|-fixtures?\.|\.d\.ts$|test-kit/;
/** More different addresses than this for one expression: the trace stops counting and reports it (`capped`). */
const CAP = 400;
const MAX_UP = 7;

const UNKNOWN = [[{ unknown: true }]];
const NONE = { m: new Map() };

function sourceFiles(root) {
  const out = [];
  const walk = (dir) => {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      if (e.name === "node_modules" || e.name === ".next") continue;
      const p = path.join(dir, e.name);
      if (e.isDirectory()) walk(p);
      else if (/\.tsx?$/.test(e.name) && !SKIP_FILE.test(e.name)) out.push(p);
    }
  };
  for (const d of ["lib", "app", "components", "i18n"]) if (fs.existsSync(path.join(root, d))) walk(path.join(root, d));
  return out;
}

function programOf(root, repo) {
  const options = { jsx: ts.JsxEmit.Preserve, target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext, moduleResolution: ts.ModuleResolutionKind.Bundler, strict: true, noEmit: true, types: [], skipLibCheck: true, skipDefaultLibCheck: true };
  const host = ts.createCompilerHost(options);
  const find = (p) => [".ts", ".tsx", "/index.ts", "/index.tsx"].map((s) => p + s).find((f) => ts.sys.fileExists(f)) ?? (/\.tsx?$/.test(p) && ts.sys.fileExists(p) ? p : undefined);
  // only the web's own files and the contracts: no package is read (faster, and the check needs none)
  host.resolveModuleNames = (names, from) =>
    names.map((n) => {
      const at = n.startsWith("@/") ? path.join(root, n.slice(2)) : n === "@contracts" || n.startsWith("@contracts/") ? path.join(repo, "packages/contracts", n === "@contracts" ? "index" : n.slice(11)) : n.startsWith(".") ? path.resolve(path.dirname(from), n) : null;
      const file = at && find(at);
      return file ? { resolvedFileName: file, extension: path.extname(file) } : undefined;
    });
  return ts.createProgram(sourceFiles(root), options, host);
}

const strip = (n) => {
  while (n && (ts.isParenthesizedExpression(n) || ts.isAsExpression(n) || ts.isNonNullExpression(n) || ts.isSatisfiesExpression(n) || ts.isAwaitExpression(n))) n = n.expression;
  return n;
};
const isFn = (n) => ts.isFunctionDeclaration(n) || ts.isArrowFunction(n) || ts.isFunctionExpression(n) || ts.isMethodDeclaration(n);
const ownerOf = (n) => {
  let p = n.parent;
  while (p && !isFn(p)) p = p.parent;
  return p;
};
const nameOf = (fn) => fn.name?.text ?? (ts.isVariableDeclaration(fn.parent) || ts.isPropertyAssignment(fn.parent) ? fn.parent.name.getText() : "");
const calledName = (c) => {
  const e = strip(c.expression);
  return ts.isIdentifier(e) ? e.text : ts.isPropertyAccessExpression(e) ? e.name.text : "";
};

/** What a function can return, as expressions (inner functions are not entered). */
function returnsOf(fn) {
  if (!ts.isBlock(fn.body)) return [fn.body];
  const out = [];
  const visit = (n) => {
    if (isFn(n)) return;
    if (ts.isReturnStatement(n) && n.expression) out.push(n.expression);
    ts.forEachChild(n, visit);
  };
  visit(fn.body);
  return out;
}

/**
 * An address is a list of parts: text, `{ api: true }`, `{ param, id }` (a parameter nobody has filled yet) or `{ unknown }`. An expression has a LIST of addresses (each branch of a condition).
 * An environment `{ m }` says what each parameter was given: `{ e, env }` (an expression, read in the caller's own environment) or `{ undef: true }`.
 */
export function traceApiCalls({ root, repo }) {
  const program = programOf(root, repo);
  const checker = program.getTypeChecker();
  const sources = program.getSourceFiles().filter((f) => !f.isDeclarationFile && f.fileName.startsWith(root + path.sep));
  const at = (n) => `${path.relative(repo, n.getSourceFile().fileName)}:${n.getSourceFile().getLineAndCharacterOfPosition(n.getStart()).line + 1}`;

  const symbolOf = (n) => {
    let s = n.parent && ts.isShorthandPropertyAssignment(n.parent) ? checker.getShorthandAssignmentValueSymbol(n.parent) : checker.getSymbolAtLocation(n);
    if (s && s.flags & ts.SymbolFlags.Alias) s = checker.getAliasedSymbol(s);
    return s;
  };
  const declarationOf = (n) => symbolOf(n)?.valueDeclaration;
  /** The function a call runs: declared, an arrow in a const, or one wrapped in a helper such as cache(...). */
  const functionOf = (call) => {
    const e = strip(call.expression);
    const s = ts.isIdentifier(e) ? symbolOf(e) : ts.isPropertyAccessExpression(e) ? symbolOf(e.name) : undefined;
    for (const d of s?.declarations ?? []) {
      if (isFn(d) && d.body) return d;
      const init = (ts.isVariableDeclaration(d) || ts.isPropertyAssignment(d)) && d.initializer ? strip(d.initializer) : null;
      if (init && isFn(init)) return init;
      if (init && ts.isCallExpression(init) && init.arguments[0] && isFn(strip(init.arguments[0]))) return strip(init.arguments[0]);
    }
    return undefined;
  };

  // ---- one pass: who calls each function, and every fetch
  const callers = new Map();
  const fetches = [];
  for (const file of sources) {
    const visit = (n) => {
      if (ts.isCallExpression(n)) {
        const fn = functionOf(n);
        if (fn) callers.set(fn, [...(callers.get(fn) ?? []), n]);
        // globalThis.fetch(...args) inside a sender is the wrapped fetch itself, not a second call
        if (calledName(n) === "originFetch" || (calledName(n) === "fetch" && !(SENDERS.test(file.fileName) && /globalThis/.test(n.expression.getText())))) fetches.push(n);
      }
      ts.forEachChild(n, visit);
    };
    visit(file);
  }

  // ---- reading an expression
  const capped = new Set();
  let ids = 0;
  const paramIds = new Map();
  const param = (d) => {
    if (!paramIds.has(d)) paramIds.set(d, ++ids);
    return [[{ param: d, id: paramIds.get(d) }]];
  };
  const unique = (list, node) => {
    const m = new Map();
    for (const parts of list) m.set(JSON.stringify(parts.map((x) => (typeof x === "string" ? x : x.api ? ["api"] : x.param ? ["param", x.id] : ["unknown"]))), parts);
    if (m.size > CAP) capped.add(node ? at(node) : "?");
    return [...m.values()].slice(0, CAP);
  };
  const join = (a, b, node) => {
    const out = [];
    for (const x of a)
      for (const y of b) {
        const z = x.filter((q) => q !== "");
        for (const q of y) {
          if (q === "") continue;
          if (typeof q === "string" && typeof z[z.length - 1] === "string") z[z.length - 1] += q;
          else z.push(q);
        }
        out.push(z);
      }
    return unique(out, node);
  };
  /** The words of an expression whose type is a closed list of words. */
  const wordsOf = (e) => {
    const t = checker.getTypeAtLocation(e);
    const all = t.isUnion() ? t.types : [t];
    return all.length > 0 && all.length <= 40 && all.every((x) => x.isStringLiteral()) ? all.map((x) => [x.value]) : null;
  };
  const bind = (fn, args, env) => {
    const m = new Map(env.m);
    fn.parameters.forEach((p, i) => m.set(p, args[i] ? { e: args[i], env } : p.initializer && ts.isIdentifier(p.name) ? { e: p.initializer, env } : { undef: true }));
    return { m };
  };
  const given = (e, env) => {
    const d = declarationOf(e);
    return d && env.m.get(d);
  };

  /** Is the expression there (not undefined)? true, false, or undefined when it cannot be known. */
  function isDefined(e, env, d = 0) {
    e = strip(e);
    if (d > 8) return undefined;
    if (ts.isIdentifier(e)) {
      if (e.text === "undefined") return false;
      const b = given(e, env);
      return b ? (b.undef ? false : isDefined(b.e, b.env, d + 1)) : undefined;
    }
    if (ts.isPropertyAccessExpression(e)) {
      const q = property(e.expression, e.name.text, env, d + 1);
      if (!q || q.length === 0) return undefined;
      return q.every((x) => x.undef) ? false : q.every((x) => x.e) ? true : undefined;
    }
    return ts.isStringLiteralLike(e) || ts.isTemplateExpression(e) || ts.isObjectLiteralExpression(e) ? true : undefined;
  }
  /** Which way a condition goes, when the arguments decide it (`post ? { method: "POST" } : {}`). */
  function isTrue(e, env, d = 0) {
    e = strip(e);
    if (d > 8) return undefined;
    if (e.kind === K.TrueKeyword) return true;
    if (e.kind === K.FalseKeyword || e.kind === K.NullKeyword) return false;
    if (ts.isObjectLiteralExpression(e) || ts.isArrayLiteralExpression(e)) return true;
    if (ts.isStringLiteral(e)) return e.text !== "";
    if (ts.isPrefixUnaryExpression(e) && e.operator === K.ExclamationToken) {
      const x = isTrue(e.operand, env, d + 1);
      return x === undefined ? undefined : !x;
    }
    if (ts.isBinaryExpression(e) && [K.EqualsEqualsEqualsToken, K.ExclamationEqualsEqualsToken].includes(e.operatorToken.kind) && e.right.getText() === "undefined") {
      const x = isDefined(e.left, env, d + 1);
      return x === undefined ? undefined : (e.operatorToken.kind === K.ExclamationEqualsEqualsToken) === x;
    }
    if (ts.isIdentifier(e)) {
      if (e.text === "undefined") return false;
      const b = given(e, env);
      return b ? (b.undef ? false : isTrue(b.e, b.env, d + 1)) : undefined;
    }
    if (ts.isPropertyAccessExpression(e)) {
      const q = property(e.expression, e.name.text, env, d + 1);
      return q?.length === 1 ? (q[0].undef ? false : q[0].e ? isTrue(q[0].e, q[0].env, d + 1) : undefined) : undefined;
    }
    return undefined;
  }
  /** The value(s) of one property of an object: `[{ e, env } | { undef } | { param }]`, or null when it cannot be read. */
  function property(e, name, env, d = 0) {
    e = strip(e);
    if (!e || d > 14) return null;
    if (e.kind === K.NullKeyword) return [{ undef: true }];
    if (ts.isObjectLiteralExpression(e)) {
      let out = [{ undef: true }];
      for (const p of e.properties) {
        if (ts.isPropertyAssignment(p) && p.name.getText().replace(/["']/g, "") === name) out = [{ e: p.initializer, env }];
        else if (ts.isShorthandPropertyAssignment(p) && p.name.text === name) out = [{ e: p.name, env }];
        else if (ts.isSpreadAssignment(p)) {
          const s = property(p.expression, name, env, d + 1);
          if (s === null) out = null;
          else if (s.some((x) => x.undef)) out = out && [...out, ...s.filter((x) => !x.undef)];
          else out = s;
        }
      }
      return out;
    }
    if (ts.isConditionalExpression(e)) {
      const way = isTrue(e.condition, env);
      if (way !== undefined) return property(way ? e.whenTrue : e.whenFalse, name, env, d + 1);
      const a = property(e.whenTrue, name, env, d + 1);
      const b = property(e.whenFalse, name, env, d + 1);
      return a && b ? [...a, ...b] : null;
    }
    if (ts.isBinaryExpression(e) && [K.BarBarToken, K.QuestionQuestionToken].includes(e.operatorToken.kind)) return property(e.left, name, env, d + 1);
    if (ts.isIdentifier(e)) {
      if (e.text === "undefined") return [{ undef: true }];
      const decl = declarationOf(e);
      if (decl && ts.isParameter(decl)) {
        const b = env.m.get(decl);
        return b ? (b.undef ? [{ undef: true }] : property(b.e, name, b.env, d + 1)) : [{ param: decl }];
      }
      return decl && ts.isVariableDeclaration(decl) && decl.initializer && ts.isIdentifier(decl.name) ? property(decl.initializer, name, env, d + 1) : null;
    }
    if (ts.isCallExpression(e)) {
      const fn = functionOf(e);
      return fn ? all(returnsOf(fn).map((r) => ({ e: r, env: bind(fn, e.arguments, env) })), name, d) : null;
    }
    if (ts.isPropertyAccessExpression(e)) {
      const q = property(e.expression, e.name.text, env, d + 1);
      return q && !q.some((x) => x.param) ? all(q, name, d) : null;
    }
    return null;
  }
  const all = (values, name, d) => {
    const out = [];
    for (const v of values) {
      const q = v.undef ? [v] : property(v.e, name, v.env, d + 1);
      if (q === null) return null;
      out.push(...q);
    }
    return out;
  };

  /** Every address (or word) an expression can be. An empty list = it never gives a value (a refusal that throws, or null). */
  function read(e, env, d = 0) {
    e = strip(e);
    if (!e || d > 22) return UNKNOWN;
    const go = (x, en = env) => read(x, en, d + 1);
    const either = (a, b) => unique([...go(a), ...go(b)], e);
    if (ts.isStringLiteralLike(e) || ts.isNumericLiteral(e)) return [[e.text]];
    if (e.kind === K.NullKeyword) return [];
    if (ts.isTemplateExpression(e)) return e.templateSpans.reduce((a, s) => join(join(a, go(s.expression), e), [[s.literal.text]], e), [[e.head.text]]);
    if (ts.isBinaryExpression(e)) {
      const op = e.operatorToken.kind;
      if (op === K.PlusToken) return join(go(e.left), go(e.right), e);
      if (op === K.AmpersandAmpersandToken) return go(e.right);
      const there = op === K.QuestionQuestionToken ? isDefined(e.left, env) : undefined;
      if (there !== undefined) return go(there ? e.left : e.right);
      return op === K.BarBarToken || op === K.QuestionQuestionToken ? either(e.left, e.right) : UNKNOWN;
    }
    if (ts.isConditionalExpression(e)) {
      const way = isTrue(e.condition, env);
      return way === undefined ? either(e.whenTrue, e.whenFalse) : go(way ? e.whenTrue : e.whenFalse);
    }
    if (ts.isIdentifier(e)) return readName(e, env, d);
    if (ts.isCallExpression(e)) return readCall(e, env, d);
    if (ts.isPropertyAccessExpression(e)) {
      const q = property(e.expression, e.name.text, env, d + 1);
      if (q && !q.some((x) => x.param)) return unique(q.flatMap((x) => (x.undef ? [[""]] : go(x.e, x.env))), e);
      return wordsOf(e) ?? UNKNOWN;
    }
    if (ts.isElementAccessExpression(e)) {
      const words = wordsOf(e);
      if (words) return words;
      // PATHS[kind]: every value of the table
      const decl = ts.isIdentifier(strip(e.expression)) ? declarationOf(strip(e.expression)) : undefined;
      const table = decl && ts.isVariableDeclaration(decl) && decl.initializer && strip(decl.initializer);
      return table && ts.isObjectLiteralExpression(table) ? unique(table.properties.flatMap((p) => (ts.isPropertyAssignment(p) ? go(p.initializer) : UNKNOWN)), e) : UNKNOWN;
    }
    return wordsOf(e) ?? UNKNOWN;
  }
  function readName(e, env, d) {
    if (e.text === "undefined") return [[""]];
    const decl = declarationOf(e);
    if (decl && ts.isParameter(decl)) {
      const b = env.m.get(decl);
      return b ? (b.undef ? [[""]] : read(b.e, b.env, d + 1)) : (wordsOf(e) ?? param(decl));
    }
    if (decl && ts.isBindingElement(decl)) {
      // ({ path, method }) => ...: the property of what the caller gave
      const root = decl.parent.parent;
      const b = ts.isParameter(root) ? env.m.get(root) : undefined;
      const q = b && !b.undef ? property(b.e, (decl.propertyName ?? decl.name).getText(), b.env, d + 1) : null;
      if (q) return unique(q.flatMap((x) => (x.undef ? (decl.initializer ? read(decl.initializer, env, d + 1) : [[""]]) : x.param ? UNKNOWN : read(x.e, x.env, d + 1))), e);
      return wordsOf(e) ?? UNKNOWN;
    }
    if (decl && ts.isVariableDeclaration(decl) && decl.initializer && !ts.isForOfStatement(decl.parent.parent)) {
      let out = read(decl.initializer, env, d + 1);
      if (decl.parent.flags & ts.NodeFlags.Const) return out;
      const words = wordsOf(e);
      if (words) return words;
      // a `let` that is set or added to later: every value it can have
      const same = symbolOf(e);
      const visit = (n) => {
        if (ts.isBinaryExpression(n) && ts.isIdentifier(n.left) && symbolOf(n.left) === same) {
          if (n.operatorToken.kind === K.EqualsToken) out = unique([...out, ...read(n.right, env, d + 1)], e);
          if (n.operatorToken.kind === K.PlusEqualsToken) out = unique([...out, ...join(out, read(n.right, env, d + 1), e)], e);
        }
        ts.forEachChild(n, visit);
      };
      visit(ownerOf(decl) ?? decl.getSourceFile());
      return out;
    }
    return wordsOf(e) ?? UNKNOWN;
  }
  function readCall(e, env, d) {
    if (checker.getTypeAtLocation(e).flags & ts.TypeFlags.Never) return []; // bad("id"): it throws
    const name = calledName(e);
    if (API_ADDRESS.has(name)) return [[{ api: true }]];
    if (name === "encodeURIComponent" || name === "String") {
      // an encoded value is ONE segment, whatever it is made of
      return wordsOf(e.arguments[0]) ?? read(e.arguments[0], env, d + 1).map((p) => (p.length === 1 && typeof p[0] === "string" ? p : [p.find((q) => q.param) ?? { unknown: true }]));
    }
    const on = strip(e.expression);
    if (ts.isPropertyAccessExpression(on) && ["trim", "toString"].includes(name)) return read(on.expression, env, d + 1);
    const fn = functionOf(e);
    const values = fn && !fn.asteriskToken ? returnsOf(fn) : [];
    if (values.length === 0) return wordsOf(e) ?? UNKNOWN;
    const inside = bind(fn, e.arguments, env);
    return unique(values.flatMap((x) => read(x, inside, d + 1)), e);
  }

  // ---- from a fetch up to the callers
  const calls = new Map();
  const reached = new Set();
  const follow = new Set();
  const inQuery = (parts, i) => parts.slice(0, i).some((s) => typeof s === "string" && s.includes("?"));
  /** The parameters of an address that are more (or less) than one whole segment: the callers must say what they are. */
  const openEnded = (parts) => parts.flatMap((x, i) => (typeof x !== "string" && x.param && !inQuery(parts, i) && !(typeof parts[i - 1] === "string" && parts[i - 1].endsWith("/") && (parts[i + 1] === undefined || (typeof parts[i + 1] === "string" && /^[/?]/.test(parts[i + 1])))) ? [x.param] : []));
  const methodsOf = (init, env) => {
    if (!init) return [["GET"]];
    const q = property(init, "method", env);
    return q ? unique(q.flatMap((x) => (x.undef ? [["GET"]] : x.param ? param(x.param) : read(x.e, x.env)))) : UNKNOWN;
  };
  /** What a caller gave, added to every environment already on the way. */
  const withGiven = (env, more) => {
    const done = new Map();
    const copy = (en) => {
      if (done.has(en)) return done.get(en);
      const n = { m: new Map() };
      done.set(en, n);
      for (const [k, v] of en.m) n.m.set(k, v.undef ? v : { e: v.e, env: copy(v.env) });
      for (const [k, v] of more.m) if (!n.m.has(k)) n.m.set(k, v);
      return n;
    };
    return copy(env);
  };
  function up(url, init, env, chain) {
    const addresses = read(url, env).filter((p) => p[0]?.api);
    if (addresses.length === 0) return;
    const methods = methodsOf(init, env);
    const need = new Set(addresses.flatMap(openEnded));
    for (const m of methods) for (const x of m) if (typeof x !== "string" && x.param) need.add(x.param);
    // a whole-segment parameter that some caller fills with a fixed word ("start", "stop"): the word matters too
    for (const p of addresses)
      p.forEach((x, i) => {
        if (typeof x === "string" || !x.param || inQuery(p, i)) return;
        const index = x.param.parent.parameters.indexOf(x.param);
        if ((callers.get(x.param.parent) ?? []).some((c) => c.arguments[index] && read(c.arguments[index], NONE).some((v) => v.length === 1 && typeof v[0] === "string" && v[0] !== ""))) need.add(x.param);
      });
    const fn = need.size > 0 && chain.length < MAX_UP ? [...need][0].parent : null;
    const sites = fn ? (callers.get(fn) ?? []) : [];
    if (sites.length > 0) {
      for (const c of sites) up(url, init, withGiven(env, bind(fn, c.arguments, NONE)), [...chain, c]);
      return;
    }
    const from = chain.filter((n) => !SENDERS.test(n.getSourceFile().fileName));
    for (const n of from) reached.add(n);
    const where = (from.length > 0 ? from : chain).map((n) => `${at(n)}${ownerOf(n) ? ` ${nameOf(ownerOf(n)) || "(a function)"}` : ""}`);
    for (const a of addresses) {
      const open = new Set(openEnded(a));
      const text = a.map((x) => (typeof x === "string" ? x : x.api ? "" : open.has(x.param) ? "{*}" : "{x}")).join("").replace(/[?#].*$/, "").replace(/([\w}-])\{x\}$/, "$1"); // "/list{x}": the last part is the query
      for (const m of methods) {
        const method = m.map((x) => (typeof x === "string" ? x : "?")).join("") || "GET";
        const key = `${method} ${text}`;
        if (!calls.has(key)) calls.set(key, { method, path: text, from: [] });
        calls.get(key).from.push(where);
        if (text.includes("{*}") || method.includes("?")) follow.add(`${key}  (${where[0]})`);
      }
    }
  }
  for (const f of fetches) up(f.arguments[0], f.arguments[1], NONE, [f]);

  const missed = [];
  for (const [fn, sites] of callers) {
    const file = fn.getSourceFile().fileName;
    if (!SENDERS.test(file) || !/^api[A-Z]/.test(nameOf(fn)) || NOT_SENDING.has(nameOf(fn))) continue;
    for (const c of sites) if (!SENDERS.test(c.getSourceFile().fileName) && !reached.has(c)) missed.push(`${at(c)} ${c.getText().slice(0, 100).replace(/\s+/g, " ")}`);
  }
  return { calls: [...calls.values()].sort((a, b) => a.path.localeCompare(b.path) || a.method.localeCompare(b.method)), missed, unfollowed: [...follow], capped: [...capped], files: sources.length };
}
