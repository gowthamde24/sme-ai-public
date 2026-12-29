import { guessFabric } from "@/lib/catalogue/fabric-guess";
import { COLOURS, FABRICS, MAX_COLOURS, MAX_NAME, MAX_PRICE_PAISE, MIN_PRICE_PAISE, PRICE_BANDS, type PriceBand } from "@/lib/api/catalogue";
import type { SaveInput } from "@/components/v2/app/catalogue/catalogue-types";

import { bigMoneyText, countNumber, dayFromShort, groupedNumber, MAX_BIG_PAISE, parseBigMoney, rupeeText, SHORT_UNIT, wholeNumber } from "./text";
import { QTY_UNITS } from "./types";
import type {
  CourseEntry, PriceEntry, ProductEntry, PropertyEntry, SellEntry, SellForm, SellStyle, ServiceEntry,
} from "./types";
import { GROUPED } from "@/lib/grouped-commas";

/**
 * The sheet's choices and the entry they make (pure: the sheet checks as the owner goes, the server action checks again with the same function, so what is saved is what was shown). A refusal is a CODE and the field it is about; the sentence is `jobs.sell.err.<code>`.
 */
export type Refusal = { ok: false; code: "name" | "price" | "band" | "minutes" | "colours" | "count" | "fee" | "seats" | "size" | "moq" | "unit" | "rates" | "day"; field: string };
export type Built<E extends SellEntry> = { ok: true; entry: E } | Refusal;
const no = (code: Refusal["code"], field: string): Refusal => ({ ok: false, code, field });

const trimmed = (s: string, max: number): string | null => {
  const t = s.trim().replace(/\s+/g, " ");
  return t.length >= 1 && t.length <= max ? t : null;
};
/** Rupees typed as "8,500" or "8500.50" to paise (₹1 to ₹10,00,000, the catalogue's own limits), or null. */
export function rupeesOf(text: string): number | null {
  const g = text.replace(/(\d)\s+(?=\d)/g, "$1_").replace(/^\s*rs\.?|\/-\s*$|[\s₹]/gi, "");
  const t = g.replace(/[,_]/g, "");
  if (!GROUPED.test(g) || !/^\d{1,7}(\.\d{1,2})?$/.test(t)) return null;
  const p = Math.round(Number(t) * 100);
  return p >= MIN_PRICE_PAISE && p <= MAX_PRICE_PAISE ? p : null;
}

/** The catalogue's price band of an exact price, the way its bands are named (the API keeps a band for everyone, the exact price only for the Owner). */
export function bandOfPaise(paise: number): PriceBand {
  if (paise < 500_000) return "under_5k";
  if (paise < 1_000_000) return "5k_10k";
  if (paise < 2_500_000) return "10k_25k";
  if (paise < 5_000_000) return "25k_50k";
  return "above_50k";
}

export const EMPTY: { [S in SellStyle]: SellForm[S] } = {
  products: { name: "", price: "", colours: [], stock: "in_stock", count: "", band: "", fabric: "" },
  services: { name: "", minutes: "30", price: "", priceFrom: false, booking: "any_day", place: "" },
  courses: { name: "", batch: "", startsOn: "", fee: "", seats: "", description: "" },
  properties: { name: "", location: "", size: "", sizeUnit: "sq_ft", price: "", status: "available", note: "" },
  pricelist: { name: "", moq: "", unit: null, rates: [{ fromQty: "", rate: "" }], goodUntil: "" },
};

const plain = (paise: number): string => String(paise / 100);
/** The form of an entry about to be changed. */
export function formOf<S extends SellStyle>(entry: Extract<SellEntry, { style: S }>): SellForm[S];
export function formOf(entry: SellEntry): SellForm[SellStyle] {
  switch (entry.style) {
    case "products":
      return { name: entry.name, price: entry.pricePaise === null ? "" : plain(entry.pricePaise), colours: entry.colours, stock: entry.stock.state === "sold_out" ? "in_stock" : entry.stock.state, count: entry.stock.state === "sold_out" ? "0" : entry.stock.count === null ? "" : String(entry.stock.count), band: entry.priceBand ?? "", fabric: entry.keep.fabric }; // sold out opens as a count of 0, so another change never puts it back in stock
    case "services":
      return { name: entry.name, minutes: entry.minutes === null ? "" : String(entry.minutes), price: entry.pricePaise === null ? "" : plain(entry.pricePaise), priceFrom: entry.priceFrom, booking: entry.booking, place: entry.place ?? "" };
    case "courses":
      return { name: entry.name, batch: entry.batch, startsOn: dayFromShort(entry.startsOn), fee: entry.feePaise === null ? "" : plain(entry.feePaise), seats: entry.total === null ? "" : String(entry.total), description: entry.description ?? "" };
    case "properties":
      return { name: entry.name, location: entry.location, size: String(entry.size), sizeUnit: entry.sizeUnit, price: entry.pricePaise === null ? "" : bigMoneyText(entry.pricePaise).replace("₹", ""), status: entry.status, note: entry.note ?? "" };
    case "pricelist":
      return { name: entry.name, moq: String(entry.moq), unit: entry.unit, rates: entry.rates.map((r) => ({ fromQty: String(r.fromQty), rate: plain(r.ratePaise) })), goodUntil: dayFromShort(entry.goodUntil) };
  }
}

/** Turns the choices into the entry (`prior` = the entry being changed: what the sheet does not ask keeps its value). */
export function buildProduct(id: string, f: SellForm["products"], prior: ProductEntry | null, ownerPrice: boolean, /** a business type with `photo_items`: the colours may stay empty, the price goes up to ₹100 crore, and there is no fabric */ item = false): Built<ProductEntry> {
  const name = trimmed(f.name, MAX_NAME);
  if (!name) return no("name", "name");
  const paise = f.price.trim() === "" ? null : (item ? parseBigMoney : rupeesOf)(f.price);
  if (f.price.trim() !== "" && paise === null) return no("price", "price");
  if (f.colours.length < (item ? 0 : 1) || f.colours.length > MAX_COLOURS || new Set(f.colours).size !== f.colours.length || !f.colours.every((c) => (COLOURS as readonly string[]).includes(c))) return no("colours", "colours");
  const count = f.count.trim() === "" ? null : countNumber(f.count);
  if (f.count.trim() !== "" && count === null) return no("count", "count");
  // out of stock opens as a count of 0: left at 0 it stays as it is, and a count that nobody wrote is never stored (one marked out by hand may have none, or 3)
  const stillOut = count === 0 && prior?.stock.state === "sold_out";
  // the exact price is the Owner's; an Admin's typed price only chooses the band the catalogue keeps for everyone
  // no price: the range the owner chose, or none ("" = none, then the assistant says that the shop tells the price); never one of ours (a customer can be told it)
  const band = paise !== null ? bandOfPaise(paise) : f.band === undefined ? prior?.priceBand ?? null : f.band === "" ? null : PRICE_BANDS.find((b) => b === f.band);
  if (band === undefined) return no("band", "band");
  return {
    ok: true,
    entry: {
      style: "products",
      id,
      name,
      photo: prior?.photo ?? null,
      pricePaise: ownerPrice && paise !== null ? paise : prior?.pricePaise ?? null,
      priceBand: band,
      colours: f.colours,
      stock: { state: count === 0 ? "sold_out" : f.stock, count: stillOut ? prior.stock.count : count },
      // the assistant tells the fabric to customers: the one chosen, else the item's own, else what the name says, never one of ours
      keep: { ...(prior?.keep ?? { zari: "none", border: null, occasions: [], active: false }), fabric: FABRICS.find((x) => x === f.fabric) ?? prior?.keep.fabric ?? (item ? null : guessFabric(name)) ?? "other", ...(item ? { product: prior?.keep.product ?? { description: null } } : {}) },
    },
  };
}
export function buildService(id: string, f: SellForm["services"]): Built<ServiceEntry> {
  const name = trimmed(f.name, 120);
  if (!name) return no("name", "name");
  // no time written = no fixed time (a gym membership); a time is 5 minutes to 24 hours
  const minutes = f.minutes.trim() === "" ? null : wholeNumber(f.minutes, 1440);
  if (f.minutes.trim() !== "" && (minutes === null || minutes < 5)) return no("minutes", "minutes");
  const price = rupeesOf(f.price);
  if (price === null) return no("price", "price");
  return { ok: true, entry: { style: "services", id, name, minutes, pricePaise: price, priceFrom: f.priceFrom, booking: f.booking, place: f.place === "" ? null : f.place } };
}
export function buildCourse(id: string, f: SellForm["courses"], prior: CourseEntry | null = null): Built<CourseEntry> {
  const name = trimmed(f.name, 120);
  if (!name) return no("name", "name");
  const batch = trimmed(f.batch, 120);
  if (!batch) return no("name", "batch");
  const fee = rupeesOf(f.fee);
  if (fee === null) return no("fee", "fee");
  const total = f.seats.trim() === "" ? null : wholeNumber(f.seats, 100_000);
  if (f.seats.trim() !== "" && total === null) return no("seats", "seats");
  if (f.startsOn.trim() !== "" && (!/^\d{4}-\d{2}-\d{2}$/.test(f.startsOn.trim()) || Number.isNaN(Date.parse(f.startsOn.trim())))) return no("day", "startsOn");
  const description = (f.description ?? "").trim() === "" ? null : trimmed(f.description, 200);
  if ((f.description ?? "").trim() !== "" && description === null) return no("name", "description");
  return { ok: true, entry: { style: "courses", id, name, batch, startsOn: f.startsOn.trim() === "" ? null : f.startsOn.trim(), feePaise: fee, seats: prior && prior.total === total ? prior.seats : total === null ? { state: "open", count: null } : { state: "left", count: total }, total, description } };
}
export function buildProperty(id: string, f: SellForm["properties"]): Built<PropertyEntry> {
  const name = trimmed(f.name, 120);
  if (!name) return no("name", "name");
  const location = trimmed(f.location, 120);
  if (!location) return no("name", "location");
  const size = wholeNumber(f.size, 10_000_000);
  if (size === null) return no("size", "size");
  const price = parseBigMoney(f.price);
  if (price === null) return no("price", "price");
  const note = f.note.trim() === "" ? null : trimmed(f.note, 200);
  if (f.note.trim() !== "" && note === null) return no("name", "note");
  return { ok: true, entry: { style: "properties", id, name, location, size, sizeUnit: f.sizeUnit, note, pricePaise: price, status: f.status } };
}
export function buildPrice(id: string, f: SellForm["pricelist"]): Built<PriceEntry> {
  const name = trimmed(f.name, 128);
  if (!name) return no("name", "name");
  const moq = wholeNumber(f.moq, 10_000_000);
  if (moq === null) return no("moq", "moq");
  if (f.unit === null || !(QTY_UNITS as readonly string[]).includes(f.unit)) return no("unit", "unit");
  const rates: PriceEntry["rates"] = [];
  for (const r of f.rates) {
    if (r.fromQty.trim() === "" && r.rate.trim() === "") continue;
    const q = wholeNumber(r.fromQty, 10_000_000);
    const p = parseBigMoney(r.rate);
    if (q === null || p === null) return no("rates", "rates");
    rates.push({ fromQty: q, ratePaise: p });
  }
  if (rates.length === 0 || rates.length > 8) return no("rates", "rates");
  for (let i = 1; i < rates.length; i++) if (rates[i].fromQty <= rates[i - 1].fromQty || rates[i].ratePaise > rates[i - 1].ratePaise) return no("rates", "rates");
  if (rates[0].fromQty < moq) return no("rates", "rates");
  if (f.goodUntil.trim() !== "" && (!/^\d{4}-\d{2}-\d{2}$/.test(f.goodUntil.trim()) || Number.isNaN(Date.parse(f.goodUntil.trim())))) return no("day", "goodUntil");
  return { ok: true, entry: { style: "pricelist", id, name, moq, unit: f.unit, rates, goodUntil: f.goodUntil.trim() === "" ? null : f.goodUntil.trim() } };
}

/** One entry out of the form of any style. */
export function buildEntry(style: SellStyle, id: string, form: SellForm[SellStyle], prior: SellEntry | null, ownerPrice: boolean, item = false): Built<SellEntry> {
  switch (style) {
    case "products":
      return buildProduct(id, form as SellForm["products"], prior?.style === "products" ? prior : null, ownerPrice, item);
    case "services":
      return buildService(id, form as SellForm["services"]);
    case "courses":
      return buildCourse(id, form as SellForm["courses"], prior?.style === "courses" ? prior : null);
    case "properties":
      return buildProperty(id, form as SellForm["properties"]);
    case "pricelist":
      return buildPrice(id, form as SellForm["pricelist"]);
  }
}

/**
 * THE PAYLOAD OF A PRODUCT: exactly what the old catalogue form sends to `saveItemAction` (components/v2/app/catalogue/ItemEditor.tsx): the whole item, `active` as it is (a new saree is not shown until it has a photo), and the exact price only when the Owner typed one.
 * What the sheet does not ask (fabric, zari, border, occasions) is carried from the item (a new one: the fabric its name says, else "other").
 */
export function productSaveInput(entry: ProductEntry, owner: boolean, typedPrice: string): SaveInput {
  const paise = typedPrice.trim() === "" ? null : (entry.keep.product ? parseBigMoney : rupeesOf)(typedPrice);
  return {
    name: entry.name,
    ...(entry.keep.product ? { product: entry.keep.product } : {}),
    fabric: entry.keep.fabric,
    colours: entry.colours,
    zari: entry.keep.zari,
    border: entry.keep.border,
    occasions: entry.keep.occasions,
    priceBand: entry.priceBand,
    stockStatus: entry.stock.state === "sold_out" ? "out_of_stock" : entry.stock.state, // a caller is told this word
    active: entry.keep.active,
    ...(owner && paise !== null ? { price: { rupees: paise / 100 } } : {}),
  };
}

/** Sold out by its count, and a count is written now with the stock choice left as it opened: the count brings the item back, as what it was (in stock, or made to order). */
export const backByCount = (entry: ProductEntry, prior: ProductEntry | null): boolean =>
  prior?.stock.state === "sold_out" && prior.stock.count === 0 && entry.stock.state === "in_stock" && (entry.stock.count ?? 0) > 0;

/** The form with the price of another one (the heard price, once the owner says it is right). */
export function withPriceOf<S extends SellStyle>(style: S, form: SellForm[S], heard: SellForm[S]): SellForm[S] {
  if (style === "courses") return { ...form, fee: (heard as SellForm["courses"]).fee };
  if (style === "pricelist") return { ...form, rates: (heard as SellForm["pricelist"]).rates };
  return { ...form, price: (heard as SellForm["products"]).price };
}
/** The heard rates follow the rows of the form while the question is open: an edited quantity stays, a removed row takes its rate with it. */
export function followRates(style: SellStyle, before: SellForm[SellStyle], after: SellForm[SellStyle], heard: SellForm[SellStyle]): SellForm[SellStyle] {
  if (style !== "pricelist") return heard;
  const old = (before as SellForm["pricelist"]).rates;
  const now = (after as SellForm["pricelist"]).rates;
  const rates = (heard as SellForm["pricelist"]).rates;
  return { ...heard, rates: now.map((r, i) => ({ fromQty: r.fromQty, rate: rates[old.includes(r) ? old.indexOf(r) : now.length === old.length ? i : -1]?.rate ?? "" })) } as SellForm["pricelist"];
}
/** The form without its price: a heard price that nobody confirmed. */
export function withoutPrice<S extends SellStyle>(style: S, form: SellForm[S]): SellForm[S] {
  if (style === "courses") return { ...form, fee: "" };
  if (style === "pricelist") return { ...form, rates: (form as SellForm["pricelist"]).rates.map((r) => ({ ...r, rate: "" })) };
  if (style === "products") return { ...form, price: "", band: "" }; // the range came from that price
  return { ...form, price: "" };
}
/** One amount exactly as it will be saved: never rounded, and what cannot be read is shown as it was written. */
function amountText(style: SellStyle, text: string): string {
  const big = style === "properties" || style === "pricelist";
  const paise = (big ? null : rupeesOf(text)) ?? parseBigMoney(text);
  if (paise === null) return text.trim();
  return style === "properties" ? bigMoneyText(paise) : rupeeText(paise);
}
/** The heard price as the question says it ("₹450", "₹68 lakh", "24+: ₹480, 100+: ₹450"); "" ONLY when no amount was heard. */
export function heardPrice(style: SellStyle, form: SellForm[SellStyle]): string {
  if (style === "pricelist") {
    const f = form as SellForm["pricelist"];
    const unit = f.unit === null ? "" : SHORT_UNIT[f.unit];
    return f.rates
      .filter((r) => r.rate.trim() !== "")
      .map((r) => {
        const from = wholeNumber(r.fromQty, 10_000_000);
        const qty = from === null ? r.fromQty.trim() : groupedNumber(from);
        return `${qty === "" ? "" : `${qty}${unit ? ` ${unit}` : ""}+: `}${amountText(style, r.rate)}`;
      })
      .join(", ");
  }
  const text = style === "courses" ? (form as SellForm["courses"]).fee : (form as SellForm["products"]).price;
  return text.trim() === "" ? "" : amountText(style, text);
}

/** Why a heard amount cannot be saved, so it is not asked but explained at once; null = it can. `max` = the most that can be saved there, in paise. */
export type PriceProblem = { why: "too_cheap" | "too_dear" | "price" | "rates"; max: number; field: "price" | "fee" | "rates" };
export function priceProblem(style: SellStyle, form: SellForm[SellStyle], item = false): PriceProblem | null {
  const big = item || style === "properties" || style === "pricelist";
  const field = style === "courses" ? "fee" : style === "pricelist" ? "rates" : "price";
  const max = big ? MAX_BIG_PAISE : MAX_PRICE_PAISE;
  const rates = style === "pricelist" ? (form as SellForm["pricelist"]).rates.filter((r) => r.rate.trim() !== "") : null;
  const texts = rates ? rates.map((r) => r.rate) : [style === "courses" ? (form as SellForm["courses"]).fee : (form as SellForm["products"]).price];
  for (const text of texts) {
    if (text.trim() === "" || (big ? parseBigMoney(text) : rupeesOf(text)) !== null) continue;
    const n = /^\s*₹?\s*([\d,]+(?:\.\d+)?)\s*(l|c)?/i.exec(text);
    const rupees = n && /^[\s₹\d,.]*(?:lakhs?|lacs?|l|crores?|cr)?\s*$/i.test(text) ? Number(n[1].replace(/,/g, "")) * (!n[2] ? 1 : n[2].toLowerCase() === "c" ? 10_000_000 : 100_000) : null;
    return { why: rupees === null ? "price" : rupees * 100 > max ? "too_dear" : rupees < 1 ? "too_cheap" : "price", max, field };
  }
  if (rates) {
    const read = rates.map((r) => ({ from: wholeNumber(r.fromQty, 10_000_000), paise: parseBigMoney(r.rate) ?? 0 }));
    if (read.every((r) => r.from !== null) && read.some((r, i) => i > 0 && ((r.from ?? 0) <= (read[i - 1].from ?? 0) || r.paise > read[i - 1].paise))) return { why: "rates", max, field };
  }
  return null;
}
