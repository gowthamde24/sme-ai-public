// @vitest-environment node
/**
 * Guard tests: secrets must never reach apps/web, and server-only code must stay off the client.
 * They scan the source tree, so a future change that violates the rule fails CI immediately.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { escapeRegExp } from "@/test/html-text";
import path from "node:path";
import { describe, expect, it } from "vitest";

const WEB_ROOT = path.resolve(import.meta.dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "../..");
const SKIP_DIRS = new Set([
  "node_modules",
  ".next",
  "coverage",
  "out",
  "build",
  ".git",
]);
const SOURCE = /\.(ts|tsx|js|jsx|mjs|cjs|json|css|md|env)$/;

function walk(dir: string, out: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (SKIP_DIRS.has(entry)) continue;
    const full = path.join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (SOURCE.test(entry) || entry.startsWith(".env")) out.push(full);
  }
  return out;
}

// This file legitimately contains the forbidden words (as patterns), so it is excluded.
const SELF = path.join(WEB_ROOT, "test", "guards.test.ts");
const files = walk(WEB_ROOT).filter(
  (f) => f !== SELF && !f.endsWith("package-lock.json"),
);

// every guard below reads the same few thousand files: each file is read ONCE (the tests only read, nothing here writes); 8 to 18 s per test on a loaded CI runner when each test read them all again
const contents = new Map<string, string>();
const read = (file: string): string => {
  let text = contents.get(file);
  if (text === undefined) contents.set(file, (text = readFileSync(file, "utf8")));
  return text;
};
const rel = (file: string) => path.relative(WEB_ROOT, file);

// Names that must not appear anywhere in apps/web.
const FORBIDDEN_NAMES: [string, RegExp][] = [
  ["service-role key", /service[_-]?role/i],
  ["JWT secret", /jwt[_-]?secret/i],
  ["Supabase secret key", /SUPABASE_SECRET/i],
  ["Supabase secret key (new naming)", /sb_secret|secret[_-]?key/i],
  [
    "database URL / password",
    /(SUPABASE_)?DB_(URL|PASSWORD)|DATABASE_URL|POSTGRES_PASSWORD/,
  ],
  ["server JWT signing material", /SUPABASE_JWT_(SECRET|KEY)|JWKS_URL/i],
];

// The only NEXT_PUBLIC_ variables allowed: they are shipped to browsers.
const ALLOWED_PUBLIC = new Set([
  "NEXT_PUBLIC_API_BASE_URL",
  "NEXT_PUBLIC_SUPABASE_URL",
  "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
  "NEXT_PUBLIC_SUPABASE_ANON_KEY", // legacy name, still accepted
  "NEXT_PUBLIC_SITE_URL", // the public address of the site (links in the sitemap and the share pictures; job BS)
  "NEXT_PUBLIC_SIGNUP_OPEN", // "0" closes public sign-up: /signup shows the early-access note instead of the form (job DH)
  "NEXT_PUBLIC_SITE_LIVE", // "1" opens the public pages to search engines at launch (job BS)
]);

describe("no secrets in apps/web", () => {
  it("scans a meaningful number of files", () => {
    expect(files.length).toBeGreaterThan(15);
    expect(files.some((f) => f.endsWith("proxy.ts"))).toBe(true);
  });

  it.each(FORBIDDEN_NAMES)(
    "contains no reference to the %s",
    (_label, pattern) => {
      const offenders = files.filter((f) => pattern.test(read(f))).map(rel);
      expect(offenders).toEqual([]);
    },
  );

  it("only exposes allow-listed NEXT_PUBLIC_ variables", () => {
    const found = new Set<string>();
    for (const file of files) {
      for (const match of read(file).matchAll(/NEXT_PUBLIC_[A-Z0-9_]+/g))
        found.add(match[0]);
    }
    expect([...found].filter((name) => !ALLOWED_PUBLIC.has(name))).toEqual([]);
  });

  it("no NEXT_PUBLIC_ name hints at a secret", () => {
    const secretish = /(SECRET|SERVICE|PRIVATE|PASSWORD|TOKEN|JWT|ROLE)/;
    for (const name of ALLOWED_PUBLIC)
      expect(
        secretish.test(name.replace("ANON_KEY", "").replace("PUBLISHABLE_KEY", "")),
      ).toBe(false);
  });

  it(".env.example keeps secrets out of NEXT_PUBLIC_ variables and holds no real values", () => {
    const example = read(path.join(REPO_ROOT, ".env.example"));
    const active = example.split("\n").filter((l) => /^[A-Z_]+=/.test(l));
    const publicLines = active.filter((l) => l.startsWith("NEXT_PUBLIC_"));
    for (const line of publicLines) {
      const name = line.split("=")[0];
      expect(ALLOWED_PUBLIC.has(name), name).toBe(true);
    }
    for (const line of active) {
      const value = line.slice(line.indexOf("=") + 1);
      expect(value, line).not.toMatch(/eyJ|sb_secret_|sk[-_]/);
    }
  });

  it("does not read process.env dynamically (that would defeat the allow-list)", () => {
    const offenders = files
      .filter(
        (f) =>
          /\.(ts|tsx)$/.test(f) &&
          !f.endsWith(".test.ts") &&
          !f.endsWith(".test.tsx"),
      )
      .filter((f) =>
        /process\.env\[|\.\.\.process\.env|Object\.\w+\(process\.env\)/.test(
          read(f),
        ),
      )
      .map(rel);
    expect(offenders).toEqual([]);
  });
});

describe("server-only code stays on the server", () => {
  const sourceFiles = files.filter(
    (f) => /\.(ts|tsx)$/.test(f) && !/\.test\.tsx?$/.test(f),
  );
  const isClient = (f: string) =>
    /^\s*["']use client["']/m.test(read(f).split("\n").slice(0, 5).join("\n"));
  const SERVER_ONLY_IMPORTS = [
    "@/lib/supabase/server",
    "@/lib/supabase/proxy-session",
    "@/lib/auth/session",
    "@/lib/api/client",
    "next/headers",
    "@supabase/ssr",
    "@supabase/supabase-js",
  ];

  it("finds the client components it is meant to police", () => {
    expect(sourceFiles.filter(isClient).length).toBeGreaterThanOrEqual(2);
  });

  it("no 'use client' file imports server-only modules", () => {
    const offenders: string[] = [];
    for (const file of sourceFiles.filter(isClient)) {
      const text = read(file);
      for (const mod of SERVER_ONLY_IMPORTS) {
        if (
          new RegExp(`from\\s+["']${escapeRegExp(mod)}["']`).test(
            text,
          )
        ) {
          offenders.push(`${rel(file)} -> ${mod}`);
        }
      }
    }
    expect(offenders).toEqual([]);
  });

  it("the browser never creates a Supabase client (auth is server-side only)", () => {
    const offenders = sourceFiles
      .filter((f) => /createBrowserClient/.test(read(f)))
      .map(rel);
    expect(offenders).toEqual([]);
  });

  it("the only code allowed to call getSession() is the data-access layer, after getUser()", () => {
    const users = sourceFiles
      .filter((f) => /\.auth\.getSession\(/.test(read(f)))
      .map(rel);
    expect(users).toEqual([path.join("lib", "auth", "session.ts")]);
    const text = read(path.join(WEB_ROOT, "lib/auth/session.ts"));
    expect(text.indexOf("auth.getUser(")).toBeGreaterThan(-1);
    expect(text.indexOf("auth.getUser(")).toBeLessThan(
      text.indexOf("auth.getSession("),
    );
  });

  it("the web never talks to Supabase PostgREST: OUR API is the only door", () => {
    const patterns: [string, RegExp][] = [
      ["a /rest/v1 URL", /\/rest\/v1/],
      ["an .rpc() call", /\.rpc\(/],
      ["a supabase.from() query", /supabase\s*\.\s*from\(/],
      ["createClient from supabase-js", /\bcreateClient\b/],
    ];
    for (const [label, pattern] of patterns) {
      const offenders = sourceFiles
        .filter((f) => pattern.test(read(f)))
        .map(rel);
      expect(offenders, label).toEqual([]);
    }
  });

  it("only lib/api/client.ts calls fetch(), always to the configured API base", () => {
    const callers = sourceFiles
      .filter((f) => /\bfetch\(/.test(read(f)))
      .map(rel);
    // The one other caller is the Ask box's transport in the BROWSER: it posts to this app's own route (a path it is given, `<workspace>/ask`), never to the API, and holds no token.
    const ASK_TRANSPORT = path.join("components", "v2", "app", "today", "ask", "transport.ts");
    // The others are browser parts that ask this app's OWN routes, never the API, and hold no token: the notification bell's poll (job BU, `<workspace>/notifications`) and the page guard (job BW, `/app/session`).
    // And the live call panel (owner, 2 Dec 2026: faster live updates): every 2 seconds while the call is live and the tab is in view it asks this app's OWN route `<workspace>/calls/<id>/lines?after=n` (a path built from the workspace and call ids): no token, never the API.
    const LIVE_LINES = path.join("components", "v2", "app", "calls", "v6", "live-lines.ts");
    expect(read(path.join(WEB_ROOT, LIVE_LINES))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    const BELL_POLL = path.join("components", "v2", "app", "notify", "use-notifications.ts");
    const SESSION_CHECK = path.join("components", "v2", "app", "robust", "RobustShell.tsx");
    // And the transport of the screens of job CC (the import's file, the export's download, a thread's reply): this app's own routes by a relative path, no token, no API address.
    const CC_POST = path.join("components", "v2", "app", "cc", "post.ts");
    // And the probe of the sign-in-with-a-provider address (job CL): the Auth server's own address, asked once from the server without following it, no token, never the API.
    const AUTHORIZE_PROBE = path.join("lib", "supabase", "authorize-probe.ts");
    // And the Lead Desk import (night 4): a file of up to 3 MB cannot go through a server action (its body limit is 1 MB), so the browser posts it to this app's OWN route `import/send/<step>` by a relative path: no token, never the API.
    const LEAD_IMPORT = path.join("components", "v2", "app", "lead-desk", "ImportScreen.tsx");
    const ADD_LEADS = path.join("components", "v2", "app", "lead-desk", "AddLeads.tsx"); // the one-screen Add leads: a file goes to this app's OWN route `<workspace>/import/send/<step>`, like the older screen above: no token, never the API
    expect(read(path.join(WEB_ROOT, ADD_LEADS))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    // And the voice preview's words (night 5): Settings > AI assistant asks this app's OWN route `<workspace>/voice-sample?...&text=1` (a relative path) for the words the preview says: no token, never the API.
    const PREVIEW_WORDS = path.join("components", "v2", "app", "assistant", "AssistantSettings.tsx");
    // And a practice call's background sound (30 Nov): the browser's audio reads one loop from this app's OWN route `<workspace>/background-bed?name=` (a path built from the workspace id): no token, never the API.
    const PRACTICE_BED = path.join("lib", "browser-voice", "audio-io.ts");
    expect(read(path.join(WEB_ROOT, PRACTICE_BED))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    // And the voice chat's and the conversation panel's sign-in (job DV, lib/browser-voice/token.ts): it asks this app's OWN route `<workspace>/voice-token` (a path it is given) for the sign-in that the API's socket wants in its first message; the socket itself is a WebSocket, not fetch().
    const VOICE_CHAT = path.join("lib", "browser-voice", "token.ts");
    // And the conversation panel's side calls (the plan's Yes / No, the history): this app's OWN route `<workspace>/conversation` (a path it is given): no token, never the API.
    const CONVERSATION_CALLS = path.join("components", "v2", "app", "today", "ask", "conversation-api.ts");
    // And "About my business" (job context-and-easy-sources): the notes' autosave, the preview and "Try it" ask this app's OWN route `<workspace>/context` (a path it is given): no token, never the API.
    const CONTEXT_POST = path.join("components", "v2", "app", "assistant", "context-post.ts");
    // And the lead-source cards (job context-and-easy-sources part B): connect, pick a Page, paste the IndiaMART key and the address / snippet ask this app's OWN route `<workspace>/lead-sources/cards` (a path it is given): no token, never the API.
    const CARDS_POST = path.join("components", "v2", "app", "lead-desk", "cards-post.ts");
    // And the pronunciation list and "Mispronounced?" (job pronunciation-quality): this app's OWN routes `<workspace>/pronunciation` and `<workspace>/pronunciation-preview` (paths they are given): no token, never the API.
    const PRON_POST = path.join("components", "v2", "app", "assistant", "pronunciation-post.ts");
    // And the "Live now" strip (owner 31 Oct): it asks this app's OWN route `<workspace>/activity` every few seconds (a path built from the workspace id): no token, never the API.
    const ACTIVITY_POLL = path.join("components", "v2", "app", "live", "activity-poll.ts");
    // And the live-call bar (app v4, owner 9 Nov 2026): it asks this app's OWN route `<workspace>/live-calls` every five seconds (a path built from the workspace id): no token, never the API.
    const LIVE_CALLS = path.join("components", "v2", "app", "live", "live-calls-store.ts");
    // And typing by voice (app v4, owner 9 Nov 2026): the browser posts a recording to this app's OWN route `<workspace>/speech-transcribe` (a path it is given): no token, never the API.
    const VOICE_INPUT = path.join("components", "v2", "app", "voice-input", "use-voice-input.ts");
    // And the language pill's memory (31 Oct): a plain POST to this app's OWN route `<workspace>/chat-language` (a path it is given): no token, never the API.
    const CHAT_LANGUAGE_POST = path.join("components", "v2", "app", "today", "ask", "chat-language-post.ts");
    // And the assistant's work cards (job assistant-does-the-work): Do it / Undo / the secure key / a setup's test post to this app's OWN route `<workspace>/assistant-work` (a path it is given): no token, never the API.
    const WORK_POST = path.join("lib", "assistant-work", "client.ts");
    // And the menu's numbers (sidebar v2): this app's OWN route `<workspace>/nav-counts` every 30 seconds while the tab is in front (a path built from the workspace id): no token, never the API.
    const NAV_COUNTS = path.join("components", "v2", "app", "use-nav-counts.ts");
    // And "What you sell" (JOBS): a photo or sheet of the owner's goes up to this app's OWN route `<workspace>/what-you-sell/upload` (a path it is given): no token, never the API.
    const SELL_UPLOAD = path.join("components", "v2", "app", "sell", "upload-post.ts");
    expect(read(path.join(WEB_ROOT, SELL_UPLOAD))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    // And "Verify your business" (KYC_PER_CLIENT): a document (jpg, png or pdf, up to 10 MB) is posted to this app's OWN route `<workspace>/phone-number/kyc-document` (a path it is given): no token, never the API; the route passes it on and drops it.
    const KYC_UPLOAD = path.join("components", "v2", "app", "phone", "KycFlow.tsx");
    // And the PIN code lookup of the verification form: the SERVER asks the public India Post directory for one 6-digit PIN (no token, nothing else sent, never the API).
    const PIN_LOOKUP = path.join("lib", "phone-kyc", "pincode.ts");
    expect(read(path.join(WEB_ROOT, PIN_LOOKUP))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, KYC_UPLOAD))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, NAV_COUNTS))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    // And the ⌘K palette's records (owner, 6 Nov): this app's OWN route `<workspace>/search?q=` a moment after the typing stops (a path built from the workspace id): no token, never the API.
    const PALETTE_SEARCH = path.join("components", "v2", "app", "palette", "CommandPalette.tsx");
    expect(read(path.join(WEB_ROOT, PALETTE_SEARCH))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    // And My AI team v2 (job ai-team-v2): the day's poll every 20 s, a helper's panel and the stand-up's sound, from this app's OWN routes `<workspace>/ai-team/day|panel|standup-audio` (paths built from the workspace id): no token, never the API.
    const AITEAM = ["AiTeamView.tsx", "HelperPanel.tsx", "StandupCard.tsx"].map((f) => path.join("components", "v2", "app", "aiteam", f));
    for (const f of AITEAM) expect(read(path.join(WEB_ROOT, f))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    // And the public website's voice gallery: after a visitor presses its button, the browser reads one fixed static list of this same site (`/samples/voices/manifest.json`): no token, never the API.
    const VOICE_GALLERY_LIST = path.join("components", "v2", "site", "v9", "gallery.tsx");
    expect(read(path.join(WEB_ROOT, VOICE_GALLERY_LIST))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    // And the website's sample calls (11 Dec 2026): a press asks this site's OWN route `/listen/{id}` for a one-minute ticket and the sound's bytes: no token, never the API.
    const SAMPLE_FETCH = path.join("lib", "site", "sample-fetch.ts");
    expect(read(path.join(WEB_ROOT, SAMPLE_FETCH))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API|https?:\/\//i);
    expect(callers).toEqual([...AITEAM, KYC_UPLOAD, PIN_LOOKUP, NAV_COUNTS, PALETTE_SEARCH, ACTIVITY_POLL, LIVE_CALLS, VOICE_INPUT, ASK_TRANSPORT, CHAT_LANGUAGE_POST, AUTHORIZE_PROBE, BELL_POLL, LIVE_LINES, CARDS_POST, CC_POST, CONTEXT_POST, CONVERSATION_CALLS, ADD_LEADS, LEAD_IMPORT, PREVIEW_WORDS, PRON_POST, SELL_UPLOAD, SESSION_CHECK, PRACTICE_BED, VOICE_CHAT, VOICE_GALLERY_LIST, SAMPLE_FETCH, WORK_POST, path.join("lib", "api", "client.ts")].sort());
    expect(read(path.join(WEB_ROOT, WORK_POST))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, LIVE_CALLS))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, VOICE_INPUT))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, CONVERSATION_CALLS))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, CONTEXT_POST))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, PRON_POST))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, CARDS_POST))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, VOICE_CHAT))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, PREVIEW_WORDS))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    expect(read(path.join(WEB_ROOT, LEAD_IMPORT))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i); // (a sheet link is typed by the person, so an address may appear in a hint)
    expect(read(path.join(WEB_ROOT, AUTHORIZE_PROBE))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API/i);
    const client = read(path.join(WEB_ROOT, "lib/api/client.ts"));
    expect(client).toMatch(/fetch\(`\$\{base\}\$\{path\}`/);
    const transport = read(path.join(WEB_ROOT, ASK_TRANSPORT));
    expect(transport).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API|https?:\/\//i);
    expect(read(path.join(WEB_ROOT, BELL_POLL))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API|https?:\/\//i);
    expect(read(path.join(WEB_ROOT, SESSION_CHECK))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API|https?:\/\//i);
    expect(read(path.join(WEB_ROOT, CC_POST))).not.toMatch(/Authorization|apiBaseUrl|NEXT_PUBLIC_API|https?:\/\//i);
  });

  it("the Supabase client is imported only by the auth plumbing, never by CRM pages or clients", () => {
    const importers = sourceFiles
      .filter((f) => !rel(f).startsWith(path.join("lib", "supabase")))
      .filter((f) => /@\/lib\/supabase\//.test(read(f)))
      .map(rel)
      .sort();
    expect(importers).toEqual(
      [
        path.join("app", "app", "actions.ts"),
        path.join("app", "app", "security", "actions.ts"),
        path.join("app", "app", "session", "route.ts"),
        path.join("app", "auth", "callback", "route.ts"), // job CL: the return of Google / Facebook swaps its one-time code for a session
        path.join("app", "auth", "confirm", "actions.ts"),
        path.join("app", "auth", "forgot", "actions.ts"),
        path.join("app", "auth", "mfa", "actions.ts"),
        path.join("app", "auth", "set-password", "actions.ts"),
        path.join("app", "login", "actions.ts"),
        path.join("app", "login", "google-action.ts"), // "Continue with Google" on the sign-in page: asks the Auth server for Google's address; signs existing people in only
        path.join("app", "signup", "actions.ts"),
        path.join("app", "staff", "actions.ts"), // the staff console's "session ended" button ends this browser's session and opens the sign-in page with ?next=/staff
        path.join("app", "signup", "check-email", "actions.ts"), // SIGNUP_BOUNCES_SCREENS: "Send it again" asks the Auth server to resend the sign-up mail (a person has no session before it is confirmed)
        path.join("app", "signup", "oauth-actions.ts"), // job CL: "Continue with Google / Facebook" asks the Auth server for the provider's address
        path.join("lib", "auth", "session.ts"),
        "proxy.ts",
      ].sort(),
    );
    const crm = sourceFiles.filter(
      (f) =>
        rel(f).startsWith(path.join("app", "app", "tenants")) ||
        rel(f).startsWith(path.join("lib", "api")),
    );
    expect(crm.length).toBeGreaterThanOrEqual(4);
    for (const file of crm) expect(read(file)).not.toMatch(/supabase/i);
  });

  // ---- T006: agent suggestions are untrusted text written by a model, shown as plain text only
  describe("agent suggestions are rendered as plain text and reviewed only through the API", () => {
    const suggestionFiles = sourceFiles.filter((f) =>
      /(suggestions-panel|review-claim-form|suggestion-actions)\.tsx?$|[\\/]agents[\\/][^\\/]+\.tsx?$|lib[\\/]api[\\/]agents\.ts$/.test(rel(f)),
    );
    const rendering = suggestionFiles.filter((f) => /\.tsx$/.test(f));

    it("finds the files it is meant to police", () => {
      const names = suggestionFiles.map(rel);
      for (const expected of [
        path.join("app", "app", "tenants", "[tenantId]", "suggestions-panel.tsx"),
        path.join("app", "app", "tenants", "[tenantId]", "review-claim-form.tsx"),
        path.join("app", "app", "tenants", "[tenantId]", "suggestion-actions.ts"),
        path.join("app", "app", "tenants", "[tenantId]", "agents", "page.tsx"),
        path.join("app", "app", "tenants", "[tenantId]", "agents", "actions.ts"),
        path.join("lib", "api", "agents.ts"),
      ])
        expect(names, expected).toContain(expected);
    });

    it("never builds an anchor, image, frame, media or script element from a suggestion", () => {
      const forbidden = /<\s*(img|iframe|frame|object|embed|video|audio|source|track|script|link|base|meta)\b/;
      expect(rendering.filter((f) => forbidden.test(read(f))).map(rel)).toEqual([]);
      // the suggestions panel and the review forms have no anchor at all; the agents page only links to internal pages
      for (const name of ["suggestions-panel.tsx", "review-claim-form.tsx"])
        expect(rendering.filter((f) => f.endsWith(name) && /<\s*a\b/.test(read(f))).map(rel)).toEqual([]);
    });

    it("never uses dangerouslySetInnerHTML, innerHTML, next/image or window.open", () => {
      for (const pattern of [/dangerouslySetInnerHTML/, /\.innerHTML\b/, /next\/image/, /window\.open/])
        expect(suggestionFiles.filter((f) => pattern.test(read(f))).map(rel)).toEqual([]);
    });

    it("a review is always the server action's call to OUR API: no fetch, no PostgREST, no supabase", () => {
      for (const file of suggestionFiles) {
        const text = read(file);
        expect(text, rel(file)).not.toMatch(/\bfetch\(|\/rest\/v1|\.rpc\(|supabase/i);
      }
    });

    it("the review forms (client component) import no server-only module", () => {
      const text = read(
        path.join(WEB_ROOT, "app/app/tenants/[tenantId]/review-claim-form.tsx"),
      );
      expect(text).not.toMatch(/@\/lib\/api\/client|@\/lib\/auth\/session|next\/headers/);
    });

    it("every href in the agents UI is an internal path built from validated ids", () => {
      for (const file of rendering) {
        for (const match of read(file).matchAll(/href=(\{[^}]*\}|"[^"]*")/g)) {
          const expr = match[1];
          expect(/^"\/|^\{`\/app\//.test(expr) || /^\{`\/app\/tenants\/\$\{tenantId\}/.test(expr), `${rel(file)}: ${expr}`).toBe(true);
        }
      }
    });
  });

  // ---- T004: evidence is untrusted text, shown as plain text and never turned into anything else
  describe("evidence is rendered as plain text", () => {
    const evidenceFiles = sourceFiles.filter((f) => {
      const r = rel(f);
      return (
        /evidence/i.test(path.basename(r)) ||
        r.startsWith(
          path.join("app", "app", "tenants", "[tenantId]", "companies"),
        ) ||
        r.startsWith(path.join("app", "app", "tenants", "[tenantId]", "leads"))
      );
    });
    const rendering = evidenceFiles.filter(
      (f) => /\.tsx$/.test(f) && !/evidence\.ts$/.test(f),
    );

    it("finds the evidence files it is meant to police", () => {
      const names = evidenceFiles.map(rel).sort();
      for (const expected of [
        path.join("app", "app", "tenants", "[tenantId]", "evidence-panel.tsx"),
        path.join(
          "app",
          "app",
          "tenants",
          "[tenantId]",
          "add-evidence-form.tsx",
        ),
        path.join("app", "app", "tenants", "[tenantId]", "evidence-actions.ts"),
        path.join("lib", "api", "evidence.ts"),
        path.join(
          "app",
          "app",
          "tenants",
          "[tenantId]",
          "companies",
          "[companyId]",
          "page.tsx",
        ),
        path.join(
          "app",
          "app",
          "tenants",
          "[tenantId]",
          "leads",
          "[leadId]",
          "page.tsx",
        ),
      ])
        expect(names, expected).toContain(expected);
      expect(rendering.length).toBeGreaterThanOrEqual(4);
    });

    it("never builds an anchor, image, frame, media, preview or script element", () => {
      const forbidden =
        /<\s*(a|img|iframe|frame|object|embed|video|audio|source|track|script|link|base|meta)\b/;
      const offenders = rendering
        .filter((f) => forbidden.test(read(f)))
        .map(rel);
      expect(offenders).toEqual([]);
    });

    it("never uses next/image, dangerouslySetInnerHTML, innerHTML or window.open", () => {
      const patterns: [string, RegExp][] = [
        ["next/image", /next\/image/],
        ["dangerouslySetInnerHTML", /dangerouslySetInnerHTML/],
        ["innerHTML", /\.innerHTML\b/],
        ["window.open", /window\.open/],
        ["a link target attribute", /\btarget=\{?["']_(blank|self|top|parent)/],
        ["an <Image", /<\s*Image\b/],
      ];
      for (const [label, pattern] of patterns) {
        const offenders = evidenceFiles
          .filter((f) => pattern.test(read(f)))
          .map(rel);
        expect(offenders, label).toEqual([]);
      }
    });

    it("never prefetches, preloads or fetches a source", () => {
      const patterns: [string, RegExp][] = [
        ["prefetch", /prefetch/i],
        ["preload", /preload/i],
        ["a rel=preconnect", /preconnect/i],
        ["router.push of data", /router\.(push|replace)\(/],
      ];
      for (const [label, pattern] of patterns) {
        const offenders = evidenceFiles
          .filter((f) => pattern.test(read(f)))
          // the explanatory comments say "prefetch" in prose; code lines are what count
          .filter((f) =>
            read(f)
              .split("\n")
              .some((l) => pattern.test(l) && !/^\s*(\/\/|\*|\/\*)/.test(l)),
          )
          .map(rel);
        expect(offenders, label).toEqual([]);
      }
    });

    it("every href in the evidence UI is an internal path built from validated ids and the opaque cursor", () => {
      const bad: string[] = [];
      let seen = 0;
      for (const file of rendering) {
        for (const match of read(file).matchAll(/href=(\{[^}]*\}|"[^"]*")/g)) {
          seen += 1;
          const expr = match[1];
          const internal =
            /^\{`\$\{here\}|^\{here\}|^\{`\/app\//.test(expr) ||
            /^"\/app/.test(expr);
          const fromEvidence =
            /\b(item|evidence|snippet|url|reference|e)\./.test(expr);
          if (!internal || fromEvidence) bad.push(`${rel(file)}: ${expr}`);
        }
      }
      expect(seen).toBeGreaterThan(0);
      expect(bad).toEqual([]);
    });

    it("the evidence row component reads evidence fields only as element children", () => {
      const panel = read(
        path.join(WEB_ROOT, "app/app/tenants/[tenantId]/evidence-panel.tsx"),
      );
      // {item.url}, {item.snippet}, {item.reference} appear only as JSX text children
      for (const field of ["url", "reference", "snippet"]) {
        const uses = [...panel.matchAll(new RegExp(`item\\.${field}\\b`, "g"))];
        expect(uses.length, field).toBeGreaterThan(0);
        for (const use of uses) {
          const before = panel.slice(Math.max(0, use.index - 40), use.index);
          const after = panel.slice(use.index, use.index + 40);
          const isChild = /\{\s*$/.test(before) && /^[^}]*\}/.test(after);
          const isGuard = /&&\s*\(?\s*$/.test(before) || /^[^}]*&&/.test(after);
          expect(
            isChild || isGuard,
            `${field} used as: ${before}${after}`,
          ).toBe(true);
        }
      }
      expect(panel).toMatch(/data-evidence="snippet"/);
    });

    it("the snippet keeps its line breaks through CSS, not markup", () => {
      const css = read(path.join(WEB_ROOT, "app/globals.css"));
      expect(css).toMatch(/\.plain-text\s*\{[^}]*white-space:\s*pre-wrap/);
    });

    it("the evidence client lives in lib/api and uses the shared API client only", () => {
      const lib = read(path.join(WEB_ROOT, "lib/api/evidence.ts"));
      expect(lib).toMatch(/from "\.\/client"/);
      expect(lib).not.toMatch(/\bfetch\(/);
      expect(lib).not.toMatch(/supabase/i);
    });
  });

  it("session cookies are written HttpOnly", () => {
    expect(read(path.join(WEB_ROOT, "lib/supabase/cookies.ts"))).toMatch(
      /httpOnly:\s*true/,
    );
  });
});

describe("sign-up is open only through the one signUp action, and the page stays under its policy", () => {
  const code = files.filter((f) => /\.(ts|tsx)$/.test(f) && !f.endsWith(".test.ts") && !f.endsWith(".test.tsx"));

  it("nothing in the app can create an account except the sign-up logic, and nothing can create one without the person's own password or as an admin", () => {
    // Open sign-up (job AD / D2, ADR 0061): the ONE place that calls the Auth server's sign-up is app/signup/signup-logic.ts (reached only by the signUp action).
    const allowed = path.join("app", "signup", "signup-logic.ts");
    const callers = code.filter((f) => /auth\.signUp\s*\(/.test(read(f))).map(rel);
    expect(callers).toEqual([allowed]);
    for (const file of code) expect(read(file), rel(file)).not.toMatch(/signInWithOtp|shouldCreateUser|admin\.createUser/);
  });

  it("no component injects raw HTML or an inline script (the one exception: schema.org data, a JSON script that is data and never runs)", () => {
    // Job CM: components/v2/site/JsonLd.tsx writes `<script type="application/ld+json">` for search engines. React would HTML-escape JSON given as a child, so it is set as text with `<` escaped.
    const jsonLd = path.join("components", "v2", "site", "JsonLd.tsx");
    for (const file of code) {
      if (rel(file) === jsonLd) continue;
      expect(read(file), rel(file)).not.toMatch(/dangerouslySetInnerHTML/);
      expect(read(file), rel(file)).not.toMatch(/<script\b/i);
    }
    const own = read(path.join(WEB_ROOT, jsonLd)).split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
    expect((own.match(/dangerouslySetInnerHTML/g) ?? []).length).toBe(1);
    expect((own.match(/<script\b/gi) ?? []).length).toBe(1);
    expect(own).toMatch(/<script type="application\/ld\+json"/);
    expect(own).toMatch(/replace\(\/<\/g/);
  });

  it("only the confirm, forgot, security and staff-money flows talk to the Auth server's factor and recovery endpoints", () => {
    const users = code.filter((f) => /auth\.(mfa|verifyOtp|resetPasswordForEmail|updateUser)/.test(read(f))).map(rel).sort();
    expect(users).toEqual(
      [
        path.join("app", "app", "security", "actions.ts"),
        path.join("app", "auth", "confirm", "actions.ts"),
        path.join("app", "auth", "forgot", "actions.ts"),
        path.join("app", "auth", "mfa", "actions.ts"),
        path.join("app", "auth", "set-password", "actions.ts"),
        path.join("app", "login", "actions.ts"),
        // the staff console's goodwill credit asks the staff member's own authenticator code again (a fresh second factor for money), the same challengeAndVerify as sign-in (decided by C2, 14 Nov)
        path.join("app", "staff", "actions.ts"),
        path.join("lib", "auth", "session.ts"),
        path.join("lib", "supabase", "proxy-session.ts"),
      ].sort(),
    );
  });

  it("a 'use server' module exports only async functions (anything else breaks the build at run time)", () => {
    for (const file of code.filter((f) => /^\s*["']use server["']/.test(read(f)))) {
      const src = read(file);
      const exported = [...src.matchAll(/^export\s+(async\s+function|function|const|let|class)\s+(\w+)/gm)];
      for (const [, kind, name] of exported)
        expect(kind, `${rel(file)}: ${name}`).toBe("async function");
    }
  });
});

describe("numbers are written the Indian way everywhere (app v4 part 9, owner 9 Nov 2026)", () => {
  it("no source file formats a number with the plain or US locale: grouping goes through en-IN (1,23,456) or the shared helpers in lib/money", () => {
    const offenders = files
      .filter((f) => /\.(ts|tsx)$/.test(f) && !/\.test\.tsx?$/.test(f))
      .filter((f) => /\.toLocaleString\(\s*\)|\.toLocaleString\(\s*["']en(-US)?["']|NumberFormat\(\s*["']en(-US)?["']|NumberFormat\(\s*\)/.test(read(f)))
      .map(rel);
    expect(offenders).toEqual([]);
  });
});

