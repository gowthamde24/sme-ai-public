import { scramble } from "./scramble";

/**
 * The browser's half of lib/site/sample-audio.ts: asks this site's own route for a ticket, then for the sound's bytes, and puts them back in order in memory. No address of a sound file ever reaches the page. No token, never the API.
 */
const HEADERS = { "x-s19-play": "1" };

export async function fetchSample(id: string, signal?: AbortSignal): Promise<ArrayBuffer> {
  const route = `/listen/${encodeURIComponent(id)}`;
  const asked = await fetch(route, { method: "POST", headers: HEADERS, cache: "no-store", signal });
  if (!asked.ok) throw new Error(`sample ticket ${asked.status}`);
  const { t, k } = (await asked.json()) as { t: string; k: string };
  const got = await fetch(`${route}?t=${encodeURIComponent(t)}`, { headers: HEADERS, cache: "no-store", signal });
  if (!got.ok) throw new Error(`sample ${got.status}`);
  const key = Uint8Array.from(atob(k), (c) => c.charCodeAt(0));
  return scramble(new Uint8Array(await got.arrayBuffer()), key).buffer;
}
