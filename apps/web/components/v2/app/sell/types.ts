import type { Reply } from "../cc/kit";
import type { Done, ListKind, SellList } from "@/lib/lists/types";
import type { ProductsReading } from "@/lib/api/what-you-sell";
import type { SaidMany } from "@/lib/sell/say-many";
import type { SellEntry, SellForm, SellNote, SellStyle } from "@/lib/sell/types";

/** What the sheet knows of the entry it is changing that the form cannot say (a course's seats are the owner's own count) and the id it minted for a NEW entry (the same one again is a retry). */
export type SaveExtra = { freshId?: string; /** a NEW saree made from a price list: the fabric read from its name */ fabric?: string; course?: { seats: { state: string; count: number | null }; total: number | null } };
/** What the reading call answers (drafts have ids the web gave them; nothing is saved). */
export type Reading = { entries: SellEntry[]; unclear: boolean; notes: SellNote[]; /** the owner's own words that were not read */ left?: string[] };

/** What the section may ask its server (Owner and Admin; null for the others, who only read). Bound to the workspace by the page. */
/** A list of the owner's own that an import can go into (the lists feature): its default price column and, when it has one, its Category column with the owner's words. */
export type ImportTarget = { id: string; name: string; priceKey: string | null; /** the name of that column ("Retail") */ priceLabel?: string | null; /** its other money columns ("Wholesale"): shown when they were read from a photo */ otherPrices?: readonly { key: string; label: string }[]; /** the column a spoken count ("4 in stock") goes into */ quantityKey?: string | null; categoryKey: string | null; categoryChoices: readonly string[] };
export type SellActions = {
  /** Import into a chosen list: read a file into rows (nothing saved), then save the checked rows. */
  previewList?: (listId: string, fileId: string) => Promise<Reply<{ rows: { name: string; cells: Record<string, string | number | boolean | null> }[]; unclear: boolean }>>;
  commitList?: (listId: string, rows: { name: string; cells: Record<string, string | number | boolean | null> }[]) => Promise<Reply<{ created: number; updated: number }>>;
  /** The items of these names that a list has already (as the API matches them: without regard to case). */
  knownRows?: (listId: string, names: string[]) => Promise<Reply<{ name: string; cells: Record<string, string | number | boolean | null> }[]>>;
  /** The catalogue's items of these names (all of it, the hidden ones too; without regard to case). */
  knownItems?: (names: string[]) => Promise<Reply<{ name: string; pricePaise: number | null }[]>>;
  /** A business type without the catalogue keeps its products in its own lists: its first one is made when the first item goes in (the same id again is a retry). */
  createList?: (input: { id: string; name: string; kind: ListKind }) => Promise<Done<SellList>>;
  save: (style: SellStyle, id: string | null, form: SellForm[SellStyle], extra?: SaveExtra) => Promise<Reply<{ entry: SellEntry; photosPath: string | null; note: "count" | null }>>;
  remove: (style: SellStyle, id: string) => Promise<Reply<{ id: string }>>;
  understand: (style: SellStyle, text: string) => Promise<Reply<{ form: SellForm[SellStyle]; /** more than one product was said: the sheet asks for one at a time */ several?: boolean; /** what was said after the price and is kept nowhere ("model 25"): shown, never dropped without a word */ left?: string; /** the name with the number that was taken as the price ("Honda Activa 125") */ fullName?: string | null; /** several products in one breath, each read by itself, and what is in none of them (`again`: what may be a product, for the box) */ many?: SaidMany | null }>>;
  /** The reading call (a real workspace, not products): the owner's words, or the id of a photo or sheet dropped first. */
  read: (style: SellStyle, request: { kind: "talk"; text: string } | { kind: "photo" | "sheet"; fileId: string }) => Promise<Reply<Reading>>;
  /** A photo or a PDF of a price list, read for a saree shop's products (C1's products reading). */
  readProducts: (fileId: string) => Promise<Reply<ProductsReading>>;
  readSheet: (style: SellStyle, from: "photos" | "sheet") => Promise<Reply<{ entries: SellEntry[] }>>;
};
/** What opens the work sheet. */
export type Work = { kind: "say" } | { kind: "add" } | { kind: "edit"; entry: SellEntry } | { kind: "read"; from: "photos" | "sheet" };
