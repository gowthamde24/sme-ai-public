/**
 * The Overview of the Developers page (owner, 29 Nov 2026; mock "Developers"): three steps and a first request in cURL, Node and Python. Developer-facing text, English by design (like an API page). The routes it names (`GET /me`, `POST /leads`, `POST /calls` with `dry_run`)
 * are C1's developer API v1 under `/api/v1` (docs/contracts/developer-api.openapi.json, which the samples are tested against). The address comes from `developerApiBase` (never typed here). Nothing here holds a secret.
 */
import { developerApiBase } from "./base";
import samples from "./samples.json";

export const STEPS = [
  { title: "Make an API key", text: "Start with a test key. Test keys never call anyone.", tab: "keys" },
  { title: "Make your first request", text: "Ask who you are, add a test lead, then try a call to it with dry_run on: everything is checked and nobody is dialled.", tab: null },
  { title: "Get results by webhook", text: "Every call outcome, summary and the details it captured are sent to your address.", tab: "hooks" },
] as const;
export const LANGS = ["curl", "node", "python"] as const;
export type Lang = (typeof LANGS)[number];
export const isLang = (v: unknown): v is Lang => typeof v === "string" && (LANGS as readonly string[]).includes(v);
export const LABEL: Readonly<Record<Lang, string>> = { curl: "cURL", node: "Node", python: "Python" };
/** The first requests in each language (a JSON file: the lines hold calls that a source scan must not mistake for code of the app); `{BASE}` is this environment's address. */
export const sampleFor = (lang: Lang, base: string = developerApiBase()): string => (samples as Record<Lang, string>)[lang].replaceAll("{BASE}", base);
