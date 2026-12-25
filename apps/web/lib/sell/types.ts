import type { Colour, Fabric, Occasion, PriceBand, Zari } from "@/lib/api/catalogue";

/**
 * WHAT YOU SELL (JOBS, owner 19 Nov; mock r3-04): one section per business, in one of five styles chosen by the business type's pack. The domain types the screens draw, one entry per style; the wire shapes they are read from are in
 * `lib/api/what-you-sell.ts` (the ONE adapter). Money is integer paise everywhere; the API sends CODES (closed words) and numbers, the words live in `jobs.sell.*`.
 */
export const SELL_STYLES = ["products", "services", "courses", "properties", "pricelist"] as const;
export type SellStyle = (typeof SELL_STYLES)[number];

/** How many are left of a product: the catalogue's three stock words plus "sold out" (a count of 0). */
export const STOCK_STATES = ["in_stock", "few_left", "made_to_order", "sold_out"] as const;
export type StockState = (typeof STOCK_STATES)[number];
/** When a service can be booked. */
export const BOOKING_WORDS = ["any_day", "not_sunday", "book_ahead"] as const;
export type Booking = (typeof BOOKING_WORDS)[number];
/** Where a service is done (More choices). */
export const PLACE_WORDS = ["at_shop", "at_home", "both"] as const;
export type Place = (typeof PLACE_WORDS)[number];
export const PROPERTY_STATUSES = ["available", "booked", "sold"] as const;
export type PropertyStatus = (typeof PROPERTY_STATUSES)[number];
export const SIZE_UNITS = ["sq_ft", "sq_yd", "acre", "cent"] as const;
export type SizeUnit = (typeof SIZE_UNITS)[number];
/** What a wholesale item is counted in: the same words as the API (services/ai-api/app/units.py, SELL_UNITS), the usual ones first. */
export const QTY_UNITS = ["piece", "metre", "kg", "set", "dozen", "bag", "box", "tonne", "sq_ft", "sq_m", "cft", "truckload"] as const;
export type QtyUnit = (typeof QTY_UNITS)[number];
/** The unit of a price-list row; null = not known, and said so: the owner chooses before it is saved, it is never a piece by itself. */
export type RowUnit = QtyUnit | null;
/** The seats of a batch: how many are left, or full. */
export const SEAT_STATES = ["open", "left", "full"] as const;
export type SeatState = (typeof SEAT_STATES)[number];

/** What the reading call may say about its drafts (C1, W4): a closed list, each with a plain sentence (`jobs.sell.note.<code>`); `row` is the draft it is about (1 to 20), when it names one. */
export const NOTE_CODES = ["price_missing", "unit_missing", "too_many", "unreadable"] as const;
export type NoteCode = (typeof NOTE_CODES)[number];
export type SellNote = { code: NoteCode; row: number | null };

export type ProductEntry = {
  style: "products";
  id: string;
  name: string;
  /** The cover photo (a signed link that runs out), or null. */
  photo: string | null;
  /** The exact price, only when the Owner set one. */
  pricePaise: number | null;
  /** The catalogue's price band, always there (the API keeps it for everyone). */
  priceBand: PriceBand | null;
  /** The variants: the colours (the catalogue's closed list). */
  colours: Colour[];
  stock: { state: StockState; count: number | null };
  /** What the catalogue keeps and the sheet does not ask: a save sends the WHOLE item, so these are carried as they are (the same payload the old form sends). */
  keep: { fabric: Fabric; zari: Zari; border: string | null; occasions: Occasion[]; active: boolean; /** an item of a business type with `photo_items` (not a saree): its description, kept as it is; the fields before it are then not sent */ product?: { description: string | null } };
};
/** `minutes` null = no fixed time (a membership); `pricePaise` null only in a DRAFT the assistant read without a stated price (a price is never guessed: the owner fills it before Save). */
export type ServiceEntry = { style: "services"; id: string; name: string; minutes: number | null; pricePaise: number | null; priceFrom: boolean; booking: Booking; place: Place | null };
export type CourseEntry = { style: "courses"; id: string; name: string; batch: string; startsOn: string | null; feePaise: number | null; seats: { state: SeatState; count: number | null }; total: number | null; /** One line about the batch (More choices), at most 200 characters. */ description?: string | null };
export type PropertyEntry = { style: "properties"; id: string; name: string; location: string; size: number; sizeUnit: SizeUnit; note: string | null; pricePaise: number | null; status: PropertyStatus };
export type PriceRate = { fromQty: number; ratePaise: number };
export type PriceEntry = { style: "pricelist"; id: string; name: string; moq: number; unit: RowUnit; /** a draft only: the API says that this word is an amount of its own ("25 kg", "half kg"), so the price is for all of it */ whole?: boolean; /** a draft that came without a unit we know: the word that was there, "" = none; it stays when the owner has chosen, so the choice can be corrected */ unitSaid?: string; rates: PriceRate[]; goodUntil: string | null };

export type SellEntry = ProductEntry | ServiceEntry | CourseEntry | PropertyEntry | PriceEntry;
export type EntryOf<S extends SellStyle> = Extract<SellEntry, { style: S }>;

/** What the section reads: the style, its entries, and whether they are the shop's real ones (`live`) or the test mode's made-up ones. */
/** `cut` = the list is longer than what was read (the first entries are shown; the page says so). */
export type SellData = { style: SellStyle; entries: SellEntry[]; live: boolean; cut?: boolean; /** the staging preview ("my business") drew the list from the sample data because the route is not there yet */ sample?: true };

/** The sheet's choices for one entry (strings as typed; the server action checks and turns them into the payload). */
export type ProductForm = { name: string; price: string; colours: Colour[]; stock: "in_stock" | "few_left" | "made_to_order"; count: string; /** the price range, chosen when no price is written ("" = none) */ band?: PriceBand | ""; /** "" = what the name says */ fabric?: Fabric | "" };
export type ServiceForm = { name: string; minutes: string; price: string; priceFrom: boolean; booking: Booking; place: Place | "" };
export type CourseForm = { name: string; batch: string; startsOn: string; fee: string; seats: string; description: string };
export type PropertyForm = { name: string; location: string; size: string; sizeUnit: SizeUnit; price: string; status: PropertyStatus; note: string };
export type PriceForm = { name: string; moq: string; unit: RowUnit; rates: { fromQty: string; rate: string }[]; goodUntil: string };
export type SellForm = { products: ProductForm; services: ServiceForm; courses: CourseForm; properties: PropertyForm; pricelist: PriceForm };
