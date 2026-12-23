/**
 * "Book this visit" on a call (C1, 22 Dec 2026): what the screen sends and gets back. The function is a server action bound to the workspace (app/app/tenants/[tenantId]/calls/book-visit-actions.ts); the screens only see this
 * shape, so a test hands them a plain function. Every text is OUR sentence chosen by the API's closed code: `message` says the day and time booked, `existing` (or null) that the number already belonged to a customer whose saved
 * name was kept. `stale` = the screen is out of date (it is read again). Nothing is ever sent to the caller.
 */
export type BookFromCallInput = { callId: string; date: string; slot: string; name: string };
export type BookFromCallResult = { ok: true; message: string; existing: string | null } | { ok: false; error: string; stale?: boolean };
export type BookFromCall = (input: BookFromCallInput) => Promise<BookFromCallResult>;
