import type { Colour, Fabric, Item, Occasion, Photo, PriceBand, StockStatus, Zari } from "@/lib/api/catalogue";

/**
 * What the add/edit form asks of the server and what it gets back (job BC). A refusal carries OUR sentence (never text from the API): `mfa` = the second factor is missing (the form points at the Security
 * page), `stale` = the screen is out of date.
 */
export type Refused = { ok: false; error: string; mfa?: boolean; stale?: boolean };

export type SaveInput = {
  name: string;
  /** An item of a business type with `photo_items` (not a saree): its description; fabric, zari, border and occasions are then not sent. Absent = a saree. */
  product?: { description: string | null };
  fabric: Fabric;
  colours: Colour[];
  zari: Zari;
  border: string | null;
  occasions: Occasion[];
  priceBand: PriceBand | null;
  stockStatus: StockStatus;
  active: boolean;
  /** Sent in ONE case: the last photo of a shown item goes, so it can no longer be shown, but the owner did not hide it. Then this is what the assistant knew before: photos change nothing. */
  assistantMayTell?: boolean;
  /** Absent = keep the exact price. Only the Owner's form ever sends it. */
  price?: { rupees: number } | { clear: true };
};
export type ItemOutcome = { ok: true; item: Item } | Refused;

/** "The assistant may talk about this", on or off (Owner and Admin). */
export type SetTell = (on: boolean) => Promise<{ ok: true } | Refused>;

export type EditorActions = {
  /** The extra fields of the business type (job CL), kept after the details are saved. Absent where the business type has none. */
  saveCustom?: (itemId: string, values: Record<string, import("@/lib/api/custom-fields").CustomValue>) => Promise<{ ok: true } | { ok: false; error: string }>;
  /** Put the item in one of the shop's categories (an id), a typed name (made when new) or none, AFTER it is saved (C1: saving never touches the category). Absent where categories are off. */
  assignCategory?: (to: { id: string } | { name: string } | null, itemId: string) => Promise<{ ok: true } | { ok: false; error: string }>;
  save: (itemId: string, input: SaveInput) => Promise<ItemOutcome>;
  remove: (photoId: string) => Promise<ItemOutcome>;
  reorder: (itemId: string, photoIds: string[]) => Promise<ItemOutcome>;
};

/** The answer of the upload route: the photo that was stored and every live photo of the item after it (fresh links). `code` is the API's closed code, or `network` / `aborted` / `bad_answer` from the browser's side. */
export type UploadResult = { ok: true; photo: Photo; photos: Photo[] } | { ok: false; code: string };
export type Uploader = (file: Blob, photoId: string, onProgress: (percent: number) => void) => Promise<UploadResult>;

/** A customer found by the lead search. Nothing but the names and the last four digits: the number never reaches the browser. */
export type LeadChoice = { leadId: string; customer: string | null; city: string | null; contactName: string | null; phoneLast4: string | null };
export type LeadSearchOutcome = { ok: true; items: LeadChoice[] } | Refused;

export type SendInput = { messageId: string; itemId: string; leadId: string; photoIds: string[]; text: string; language: string; keepRecord: boolean; /** the Owner or an Admin pressed Send: one press sends it when the saved message waits for nothing but a person's OK and has no flag (lib/outbox/one-press.ts) */ sendNow?: boolean };
export type SendOutcome =
  | { ok: true; state: "sent" | "queued" | "needs_approval" | "blocked"; text: string; why: string | null; recordText: string }
  | Refused;
export type SendActions = {
  search: (query: string) => Promise<LeadSearchOutcome>;
  send: (input: SendInput) => Promise<SendOutcome>;
};

/** "Select" on the catalogue: the same customer search and send as one item's page, plus which customers have an open chat and whether one chat is open. */
export type ManyActions = SendActions & {
  openChats: () => Promise<{ ok: true; ids: string[] }>;
  windowOf: (leadId: string) => Promise<{ ok: true; state: "open" | "closed" | "unknown" }>;
};
