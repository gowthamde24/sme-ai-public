/**
 * The call's background sound in a PRACTICE call (C1's docs/contracts/practice-call.md): `ready.background {id, url, gain_db, speaking_gain_db}`, absent = off. The page plays it, so that a rehearsal sounds
 * like the call. Only the loops the API itself serves are taken (their name is read out of the address), and they are fetched through our own address (the page never calls the API; connect-src stays 'self').
 */
export type CallBackground = { name: string; gain: number; speakingGain: number };

const NAME = /^(?:https?:\/\/[^/]+)?\/v1\/background-samples\/([a-z0-9_]{1,40})\.mp3(?:\?.*)?$/;
/** Decibels to a gain, kept between silence and full: a number that is not one means no sound. */
const gainOf = (db: unknown): number | null => (typeof db === "number" && Number.isFinite(db) && db <= 0 && db >= -80 ? 10 ** (db / 20) : null);

export function parseBackground(raw: unknown): CallBackground | null {
  if (typeof raw !== "object" || raw === null) return null;
  const r = raw as Record<string, unknown>;
  const name = typeof r.url === "string" && r.url.length <= 500 ? NAME.exec(r.url)?.[1] : undefined;
  const gain = gainOf(r.gain_db);
  const speaking = gainOf(r.speaking_gain_db);
  return name && gain !== null && speaking !== null ? { name, gain, speakingGain: speaking } : null;
}

/** Our own address that serves a loop, from the address of the workspace page (null outside one). */
export const backgroundAddress = (pathname: string, name: string): string | null => {
  const base = /^\/app\/tenants\/[0-9a-f-]{36}/i.exec(pathname)?.[0];
  return base ? `${base}/background-bed?name=${name}` : null;
};
