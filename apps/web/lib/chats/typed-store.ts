/**
 * What a person typed in a chat and did not send, kept while the tab is open: the chat is drawn anew when a waiting reply appears, and the person may leave to connect WhatsApp and come back; the words are still in the box.
 * ONE entry per person and chat for every box (the normal one and the queue's), so clearing it clears them all, also when the answer comes after the person left the chat. The words, the language and the ids of a send whose answer was lost stay
 * TOGETHER: pressing Send again after the chat was drawn anew is the same message, never a second one.
 * In memory only: nothing is stored on the device or sent anywhere. It is kept per user id AND emptied when the person is signed out: every sign-out and every lost session goes to the sign-in page, and its form says "sme:left"
 * (app/login/login-form.tsx; an event, so no other page carries anything for this). The next person at a shared computer never sees it.
 */
export type Typed = { readonly text: string; readonly language: string; /** the id of a send that has no answer yet, with what it was made for */ readonly ids: Readonly<Partial<Record<SendKind, { readonly made: string; readonly id: string }>>> };
export type SendKind = "reply" | "queue";
export const NOTHING: Typed = { text: "", language: "en", ids: {} };

const kept = new Map<string, Typed>();
const listeners = new Set<() => void>();
const tell = () => listeners.forEach((l) => l());
export const watchTyped = (l: () => void): (() => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};
/** `user id:chat id`. Without a user id nothing would be safe to keep, so it is required. */
export const typedKey = (userId: string, leadId: string): string => `${userId}:${leadId}`;
export const readTyped = (key: string): Typed => kept.get(key) ?? NOTHING;
const put = (key: string, next: Typed) => {
  if (next.text === "" && next.language === NOTHING.language) kept.delete(key);
  else kept.set(key, next);
  tell();
};
/** An emptied box drops the ids: the same words typed later are a new message. */
export const typeText = (key: string, text: string): void => put(key, { ...readTyped(key), text, ...(text.trim() === "" ? { ids: {} } : {}) });
export const typeLanguage = (key: string, language: string): void => put(key, { ...readTyped(key), language });

/** The id of sending exactly this (`made`: the words, and the language where it matters): the one kept for it, else a new one. It is kept only beside words that are still in the box, so nothing comes back after a sign-out. */
export function sendId(key: string, kind: SendKind, made: string): string {
  const now = readTyped(key);
  const had = now.ids[kind];
  if (had?.made === made) return had.id;
  const id = crypto.randomUUID();
  if (now.text.trim() !== "") put(key, { ...now, ids: { ...now.ids, [kind]: { made, id } } });
  return id;
}
/** The id of a send of these very words by the OTHER box whose answer was lost, or null: before this box sends them, it is asked what became of that one (review of #1731, M1: the customer must never get the words twice). */
export function unanswered(key: string, kind: SendKind, words: string): string | null {
  const had = readTyped(key).ids[kind];
  return had && had.made.slice(had.made.indexOf("\u0000") + 1) === words ? had.id : null;
}
/** An answer came back for this id (or it is not to be used again): the next press is a new message. Another, newer id is left alone. */
export function dropId(key: string, kind: SendKind, id?: string): void {
  const now = readTyped(key);
  const had = now.ids[kind];
  if (!had || (id !== undefined && had.id !== id)) return;
  put(key, { ...now, ids: { ...now.ids, [kind]: undefined } });
}
/** These words went: the box is emptied, unless the person has typed something else since. */
export function clearSent(key: string, words: string): void {
  if (readTyped(key).text.trim() === words.trim()) typeText(key, "");
}
/** Everything of one chat ("Not a customer" removed it), whoever typed it. */
export function forgetTypedChat(leadId: string): void {
  for (const key of [...kept.keys()]) if (key.endsWith(`:${leadId}`)) kept.delete(key);
  tell();
}
/** Everything (signing out, a lost session). */
export function forgetTyped(): void {
  if (kept.size === 0) return;
  kept.clear();
  tell();
}
/** Another person is signed in under the same page (signed out and in again in another tab): what is not theirs goes. */
export function forgetOthers(userId: string): void {
  let gone = false;
  for (const key of [...kept.keys()]) if (!key.startsWith(`${userId}:`)) gone = kept.delete(key) || gone;
  if (gone) tell();
}
if (typeof window !== "undefined") window.addEventListener("sme:left", forgetTyped);
