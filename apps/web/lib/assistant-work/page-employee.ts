/**
 * The AI employee whose page is open (owner, 25 Dec 2026: "change an employee by voice or typing on its own page"), or null anywhere else. The box "Tell <name> what to change" sets it while it is on the screen; every message to the
 * assistant (typed: ask/transport.ts; spoken: lib/browser-voice/client.ts) then carries the id, and the API changes THIS employee and no other. A variable only: the assistant's code is on every page.
 */
let current: string | null = null;

export const pageEmployee = (): string | null => current;

/** Set while the page is on the screen; the answer clears it again (only when it is still this one: the next page may have set its own first). */
export function onEmployeePage(id: string): () => void {
  current = id;
  return () => {
    if (current === id) current = null;
  };
}
