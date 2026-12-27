import type { Done } from "@/lib/sources/types";

/** The source cards' calls: this app's OWN route `<workspace>/lead-sources/cards` (a path it is given), never the API, no token. Anything that is not a clear answer is the closed word "down". */
export type CardsBody =
  | { op: "cards" }
  | { op: "meta_connect"; consentConfirmed?: true }
  | { op: "meta_pages" }
  | { op: "meta_select"; pageId: string }
  | { op: "meta_disconnect" }
  | { op: "meta_fetch" }
  | { op: "meta_outcome" }
  | { op: "indiamart_key"; key: string; consentConfirmed?: true }
  | { op: "indiamart_disconnect" }
  | { op: "pull" }
  | { op: "email"; rotate?: boolean }
  | { op: "website" }
  | { op: "portals" }
  | { op: "resume"; card: string }
  | { op: "test"; card: string }
  | { op: "disconnect"; card: string }
  | { op: "connect"; card: string; consentConfirmed?: true }
  | { op: "rotate"; card: string }
  | { op: "cost"; source: string; paise: number };
export type CardsPost = (body: CardsBody) => Promise<Done<never>>;

export function makeCardsPost(endpoint: string, fetcher: typeof fetch = (...a) => fetch(...a)): CardsPost {
  return async (body) => {
    try {
      const res = await fetcher(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), cache: "no-store", credentials: "same-origin", redirect: "error" });
      if (!res.ok) return { ok: false, error: res.status === 404 ? "forbidden" : "down" };
      const json = (await res.json()) as { ok?: unknown; data?: unknown; error?: unknown };
      if (json && json.ok === true && "data" in json) return json as Done<never>;
      return { ok: false, error: (typeof json?.error === "string" ? json.error : "down") as "down" };
    } catch {
      return { ok: false, error: "down" };
    }
  };
}
