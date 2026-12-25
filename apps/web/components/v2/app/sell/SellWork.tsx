"use client";

import { ArrowRight, Check, Trash2, Upload, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { COLOURS, FABRICS, MAX_COLOURS, PRICE_BANDS } from "@/lib/api/catalogue";
import { guessFabric } from "@/lib/catalogue/fabric-guess";
import { fileKindOf, MAX_FILE_BYTES } from "@/lib/assistant-work/files";
import { buildEntry, EMPTY, followRates, formOf, heardPrice, type PriceProblem, priceProblem, type Refusal, withoutPrice, withPriceOf } from "@/lib/sell/forms";
import { isEntryId, newEntryId } from "@/lib/sell/ids";
import { leftParts } from "@/lib/sell/left-of-read";
import { BATCH_EXAMPLE, bigMoneyText, NAME_EXAMPLE, NOTE_EXAMPLE, PLACE_EXAMPLE, rupeeText, SAY_EXAMPLE, SIZE_SHORT } from "@/lib/sell/text";
import { BOOKING_WORDS, PLACE_WORDS, PROPERTY_STATUSES, QTY_UNITS, SIZE_UNITS, type PriceEntry, type PriceForm, type QtyUnit, type SellEntry, type SellForm, type SellNote, type SellStyle } from "@/lib/sell/types";

import { JobChip } from "../ds/JobChip";
import { MoreBox } from "../jobs/pages/parts";
import { VoiceMic } from "../voice-input/VoiceMic";
import { makeT, type Say, type Words } from "../words";
import { focusNext, HeardPrice, PutBack } from "./HeardPrice";
import { SellRowBody } from "./SellRow";
import { postSellFile } from "./upload-post";
import { ImportTable, knownText } from "./ImportTable";
import { parseSheetText, rowsFromCells, rowsFromDrafts, restatus, takenFromName, fabricIn, ITEM_MAX_RUPEES, LIST_MAX_RUPEES, type ImportRow, type Parsed } from "@/lib/sell/sheet-parse";
import { xlsxCells } from "@/lib/sell/xlsx-cells";
import { targetOf } from "@/lib/lists/target";
import { shortUnit, unitWord as wordOf } from "./sell-text";
import type { ImportTarget, SaveExtra, SellActions, Work } from "./types";
import { EXAMPLE_PH } from "@/lib/examples/types";

/** The greyed examples of the form: the Say it sentence, the name box and (when the page has one) the price box; placeholders only, never a value. */
export type SellExamples = { say: string; name: string; price?: string };
const FOCUSABLE = 'a[href],button:not([disabled]),textarea:not([disabled]),input:not([disabled]),select:not([disabled]),[tabindex]:not([tabindex="-1"])';
/** The plain field (owner, 25 Nov 2026: no fill-in-the-blank sentences): a label above, the field full width, rounded corners, no tint. */
const inputCls = "min-h-11 w-full rounded-lg border border-edge bg-transparent px-3 text-[16px] text-ink outline-none focus:border-brand-edge aria-[invalid=true]:border-red-text";
const pill = "min-h-11 rounded-md border border-edge bg-surface-2 px-3.5 text-[16px] font-semibold text-ink outline-none focus:border-brand-edge aria-[invalid=true]:border-red-text";
const nameBox = "min-h-12 w-full rounded-xl border border-edge bg-surface px-3.5 text-[16px] text-ink outline-none focus:border-brand-edge aria-[invalid=true]:border-red-text";
const btnMain = "jb-press inline-flex min-h-12 items-center justify-center gap-2 rounded-md border border-brand-edge bg-brand px-6 text-[16px] font-bold text-on-brand disabled:opacity-60";
const btnQuiet = "jb-press inline-flex min-h-12 items-center justify-center rounded-md border border-edge bg-surface px-5 text-[16px] font-semibold text-ink";

/** What the owner must still hear of what was just saved: where its photos go (`null` = nothing waits for one), and that a count was not kept. */
type Kept = { photos: { path: string; many: boolean } | null; noCount: boolean };
/** The names that were looked up in the list or the catalogue: the price that is there (null = none), or `false` = no such item. */
type Looked = ReadonlyMap<string, { price: number | null } | false>;
type View =
  | { v: "say"; /** the box holds the words that were left out of what was just saved */ again?: true; saved?: Kept }
  /** `fresh` = the id of a NEW entry (minted once per opening, or the draft's own): the same one again is a retry, never a second row. */
  | { v: "form"; id: string | null; fresh: string | null; form: SellForm[SellStyle]; prior: SellEntry | null; hint: string | null; /** the drafts still waiting on the "I understood" card: after this one is saved the card comes back */ back?: SellEntry[]; /** the card behind it: its words and the prices already confirmed */ card?: { text: string | null; yes: readonly string[]; photo?: boolean; notes: SellNote[]; second?: readonly string[] }; /** what was said, shown above the form */ said?: string | null; /** the part of it that is kept nowhere */ left?: string; /** the form with the price that was heard: a question until it is answered */ heard?: SellForm[SellStyle] | null; /** the name with the number that was taken as the price ("Honda Activa 125"): a button puts it back once the price is not `fullPrice` */ fullName?: string | null; fullPrice?: string }
  | { v: "pick"; from: "photos" | "sheet" }
  /** A saree shop's price list, read and waiting for the owner to check it: nothing is added until the button. */
  | { v: "import"; rows: ImportRow[]; /** the owner's own words, shown above the row they became */ said?: string; /** what of them is in no row */ left?: string; file: string; cut: boolean; saved: number; /** the shop's list is found or made only when these rows are added (they were said, or are the first of a shop with no list): a file that cannot be read leaves no empty list behind */ listLater?: boolean; /** what was saved and still needs a photo or its count */ kept?: Kept; /** names (lower case) already added from this list: the same saree again is left out */ added?: string[]; /** into one of the owner's lists: which, its price and Category columns, and the Category given to rows that have none */ list?: { id: string; name: string; priceKey: string | null; categoryKey: string | null; choices: readonly string[]; fill: string }; reading?: "ai_vision" | "text_layer" | null; unreadable?: boolean }
  | { v: "understood"; entries: SellEntry[]; text: string | null; notes: SellNote[]; /** the entries whose heard price the owner confirmed */ yes?: readonly string[]; /** the owner asked for a second one of the same name */ second?: readonly string[]; /** what was said and is kept nowhere */ left?: string; /** read from a photo or a PDF: its prices are asked too, in one question */ photo?: boolean; fullName?: string | null; fullPrice?: string }
  | { v: "done"; entry: SellEntry; photosPath: string | null; note: boolean }
  /** A row of an uploaded price list: it has no id of its own, so it is shown and changed on the Price list page. */
  | { v: "uploaded"; entry: SellEntry }
  | { v: "message"; text: string; href: string | null };

function Fld({ label, hint, children }: { label: string; hint?: string | null; children: ReactNode }) {
  return (
    <label className="flex min-w-0 flex-col gap-1.5">
      <span className="text-[15px] font-bold text-ink">{label}</span>
      {children}
      {hint ? <span className="text-[14px] font-normal text-muted">{hint}</span> : null}
    </label>
  );
}
function Num({ value, onChange, label, invalid, placeholder }: { value: string; onChange: (v: string) => void; label: string; invalid?: boolean; /** a greyed example (never a value) */ placeholder?: string }) {
  return <input type="text" inputMode="decimal" autoComplete="off" data-voice="never" aria-label={label} aria-invalid={invalid ? true : undefined} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} className={`${inputCls} ${EXAMPLE_PH}`} />;
}
function Pick<T extends string>({ value, onChange, options, label, invalid }: { value: T; onChange: (v: T) => void; options: readonly { id: T; text: string }[]; label: string; invalid?: boolean }) {
  return (
    <select aria-label={label} aria-invalid={invalid ? true : undefined} value={value} onChange={(e) => onChange(e.target.value as T)} className={inputCls}>
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.text}
        </option>
      ))}
    </select>
  );
}

function ColourButton({ chosen, open, onToggle, t, invalid }: { chosen: readonly string[]; open: boolean; onToggle: () => void; t: Say; invalid: boolean }) {
  return (
    <button type="button" data-part="colours-open" aria-expanded={open} data-invalid={invalid ? "" : undefined} onClick={onToggle} className={`${inputCls} jb-press text-left data-[invalid]:border-red-text`}>
      {chosen.length === 0 ? t("jobs.sell.p.pick") : chosen.length === 1 ? t("jobs.sell.colour.one") : t("jobs.sell.colour.n", { n: chosen.length })}
    </button>
  );
}
function ColourPanel({ chosen, onChange, t }: { chosen: readonly string[]; onChange: (c: string[]) => void; t: Say }) {
  return (
    <span role="group" aria-label={t("jobs.sell.p.colours")} data-part="colours" className="flex flex-wrap gap-1.5">
      {COLOURS.map((c) => {
        const on = chosen.includes(c);
        const full = !on && chosen.length >= MAX_COLOURS;
        return (
          <button key={c} type="button" aria-pressed={on} disabled={full} onClick={() => onChange(on ? chosen.filter((x) => x !== c) : [...chosen, c])} className={`jb-press min-h-9 rounded-md border px-3 text-[14px] font-semibold disabled:opacity-40 ${on ? "border-brand-edge bg-brand-bg text-brand-text" : "border-edge bg-surface text-ink"}`}>
            {t(`catalogue.colour.${c}`)}
          </button>
        );
      })}
      <span className="basis-full text-[13px] text-muted">{t("jobs.sell.p.colours.max", { n: MAX_COLOURS })}</span>
    </span>
  );
}

function Fields({ style, form, set, t, bad, owner, eg, item = false }: { /** `photo_items`: no fabric, and the colours may stay empty */ item?: boolean; /** the example name for this business type */ eg: SellExamples; style: SellStyle; form: SellForm[SellStyle]; set: (f: SellForm[SellStyle]) => void; t: Say; bad: Refusal | null; owner: boolean }) {
  const inv = (field: string) => bad?.field === field;
  const [coloursOpen, setColoursOpen] = useState(style === "products" && !item && (form as SellForm["products"]).colours.length === 0);
  const u = <K extends string>(k: K, v: unknown) => set({ ...form, [k]: v } as SellForm[SellStyle]);
  const name = (
    <label className="flex flex-col gap-1.5">
      <span className="text-[15px] font-bold text-ink">{t("jobs.sell.f.name")}</span>
      <input type="text" name="name" maxLength={128} autoComplete="off" data-voice="allow" aria-invalid={inv("name") ? true : undefined} value={(form as { name: string }).name} onChange={(e) => u("name", e.target.value)} placeholder={eg.name} className={`${nameBox} ${EXAMPLE_PH}`} />
    </label>
  );
  const options = <T extends string>(ids: readonly T[], key: string): { id: T; text: string }[] => ids.map((id) => ({ id, text: t(`${key}.${id}`) }));
  const grid = "grid grid-cols-1 gap-4 min-[420px]:grid-cols-2";
  if (style === "products") {
    const f = form as SellForm["products"];
    return (
      <>
        {name}
        <Fld label={t("jobs.sell.f.price")}>
          <Num value={f.price} onChange={(v) => u("price", v)} label={t("jobs.sell.f.price")} invalid={inv("price")} placeholder={eg.price} />
        </Fld>
        {f.price.trim() === "" ? (
          <Fld label={t("catalogue.field.price_band")}>
            <Pick value={f.band ?? ""} onChange={(v) => u("band", v)} options={[{ id: "" as const, text: t("catalogue.band.none") }, ...options(PRICE_BANDS, "catalogue.band")]} label={t("catalogue.field.price_band")} />
          </Fld>
        ) : null}
        {item ? null : <Fld label={t("catalogue.field.fabric")}>
          <Pick value={f.fabric || (guessFabric(f.name) ?? "other")} onChange={(v) => u("fabric", v)} options={options(FABRICS, "catalogue.fabric")} label={t("catalogue.field.fabric")} />
        </Fld>}
        <div role="group" aria-label={t("jobs.sell.p.colours")} className="flex flex-col gap-1.5">
          <span className="text-[15px] font-bold text-ink">{t("jobs.sell.p.colours")}</span>
          <ColourButton chosen={f.colours} open={coloursOpen} onToggle={() => setColoursOpen((o) => !o)} t={t} invalid={inv("colours")} />
          {coloursOpen ? <ColourPanel chosen={f.colours} onChange={(c) => u("colours", c)} t={t} /> : null}
        </div>
        {!owner ? <p className="m-0 text-[13.5px] text-muted">{t("jobs.sell.p.admin")}</p> : null}
        <div className={grid}>
          <Fld label={t("jobs.sell.f.stock")}>
            <Pick value={f.stock} onChange={(v) => u("stock", v)} options={options(["in_stock", "few_left", "made_to_order"] as const, "jobs.sell.stock")} label={t("jobs.sell.f.stock")} />
          </Fld>
          <Fld label={t("jobs.sell.f.count")}>
            <Num value={f.count} onChange={(v) => u("count", v)} label={t("jobs.sell.f.count")} invalid={inv("count")} />
          </Fld>
        </div>
      </>
    );
  }
  if (style === "services") {
    const f = form as SellForm["services"];
    return (
      <>
        {name}
        <div className={grid}>
          <Fld label={t("jobs.sell.f.minutes.l")}>
            <Num value={f.minutes} onChange={(v) => u("minutes", v)} label={t("jobs.sell.f.minutes.l")} invalid={inv("minutes")} />
          </Fld>
          <Fld label={t("jobs.sell.f.price")}>
            <Num value={f.price} onChange={(v) => u("price", v)} label={t("jobs.sell.f.price")} invalid={inv("price")} placeholder={eg.price} />
          </Fld>
        </div>
        <Fld label={t("jobs.sell.f.booking")}>
          <Pick value={f.booking} onChange={(v) => u("booking", v)} options={options(BOOKING_WORDS, "jobs.sell.booking")} label={t("jobs.sell.f.booking")} />
        </Fld>
      </>
    );
  }
  if (style === "courses") {
    const f = form as SellForm["courses"];
    return (
      <>
        {name}
        <Fld label={t("jobs.sell.f.batch")}>
          <input type="text" aria-label={t("jobs.sell.f.batch")} aria-invalid={inv("batch") ? true : undefined} data-voice="allow" value={f.batch} maxLength={120} onChange={(e) => u("batch", e.target.value)} placeholder={BATCH_EXAMPLE} className={inputCls} />
        </Fld>
        <Fld label={t("jobs.sell.f.starts")}>
          <input type="date" aria-label={t("jobs.sell.f.starts")} aria-invalid={inv("startsOn") ? true : undefined} value={f.startsOn} onChange={(e) => u("startsOn", e.target.value)} className={inputCls} />
        </Fld>
        <div className={grid}>
          <Fld label={t("jobs.sell.f.fee")}>
            <Num value={f.fee} onChange={(v) => u("fee", v)} label={t("jobs.sell.f.fee")} invalid={inv("fee")} />
          </Fld>
          <Fld label={t("jobs.sell.f.seats")}>
            <Num value={f.seats} onChange={(v) => u("seats", v)} label={t("jobs.sell.f.seats")} invalid={inv("seats")} />
          </Fld>
        </div>
      </>
    );
  }
  if (style === "properties") {
    const f = form as SellForm["properties"];
    return (
      <>
        {name}
        <Fld label={t("jobs.sell.f.location")}>
          <input type="text" aria-label={t("jobs.sell.f.location")} aria-invalid={inv("location") ? true : undefined} data-voice="allow" value={f.location} maxLength={120} onChange={(e) => u("location", e.target.value)} placeholder={PLACE_EXAMPLE} className={inputCls} />
        </Fld>
        <div className={grid}>
          <Fld label={t("jobs.sell.f.size")}>
            <Num value={f.size} onChange={(v) => u("size", v)} label={t("jobs.sell.f.size")} invalid={inv("size")} />
          </Fld>
          <Fld label={t("jobs.sell.f.size.unit")}>
            <Pick value={f.sizeUnit} onChange={(v) => u("sizeUnit", v)} options={SIZE_UNITS.map((id) => ({ id, text: SIZE_SHORT[id] }))} label={t("jobs.sell.f.size.unit")} />
          </Fld>
        </div>
        <Fld label={t("jobs.sell.f.price")} hint={t("jobs.sell.r.price.help")}>
          <Num value={f.price} onChange={(v) => u("price", v)} label={t("jobs.sell.f.price")} invalid={inv("price")} placeholder={eg.price} />
        </Fld>
        <Fld label={t("jobs.sell.f.status")}>
          <Pick value={f.status} onChange={(v) => u("status", v)} options={options(PROPERTY_STATUSES, "jobs.sell.status")} label={t("jobs.sell.f.status")} />
        </Fld>
      </>
    );
  }
  const f = form as PriceForm;
  const unit = f.unit;
  const units: { id: QtyUnit | ""; text: string }[] = [...(unit === null ? [{ id: "" as const, text: t("jobs.sell.unit.pick") }] : []), ...QTY_UNITS.map((id) => ({ id, text: t(`jobs.sell.unit.${id}`) }))]; // nothing is chosen for the owner
  const setRate = (i: number, k: "fromQty" | "rate", v: string) => u("rates", f.rates.map((r, n) => (n === i ? { ...r, [k]: v } : r)));
  return (
    <>
      {name}
      <div className={grid}>
        <Fld label={t("jobs.sell.f.moq")}>
          <Num value={f.moq} onChange={(v) => u("moq", v)} label={t("jobs.sell.f.moq")} invalid={inv("moq")} />
        </Fld>
        <Fld label={t("jobs.sell.f.unit")}>
          <Pick value={f.unit ?? ""} onChange={(v) => u("unit", v === "" ? null : v)} options={units} label={t("jobs.sell.f.unit")} invalid={inv("unit")} />
        </Fld>
      </div>
      <fieldset data-part="rates" className="m-0 flex min-w-0 flex-col gap-2.5 border-0 p-0">
        <legend className="mb-1 text-[15px] font-bold text-ink">{t("jobs.sell.w.rates")}</legend>
        <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_2.75rem] gap-x-3 text-[14px] font-semibold text-muted" aria-hidden="true">
          <span>{unit === null ? t("jobs.sell.w.from") : t("jobs.sell.w.col.from", { unit: shortUnit(unit) || wordOf(t, unit, 2) })}</span>
          <span>{unit === null ? t("jobs.sell.f.rate") : t("jobs.sell.w.col.rate", { per: wordOf(t, unit, 1) })}</span>
          <span />
        </div>
        {f.rates.map((r, i) => (
          <div key={i} data-part="rate" className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_2.75rem] items-center gap-x-3">
            <Num value={r.fromQty} onChange={(v) => setRate(i, "fromQty", v)} label={t("jobs.sell.w.from")} invalid={inv("rates")} />
            <Num value={r.rate} onChange={(v) => setRate(i, "rate", v)} label={t("jobs.sell.f.rate")} invalid={inv("rates")} />
            {f.rates.length > 1 ? (
              <button type="button" aria-label={t("jobs.sell.w.remove")} onClick={() => u("rates", f.rates.filter((_, n) => n !== i))} className="jb-press grid size-11 shrink-0 place-items-center rounded-full text-muted">
                <Trash2 aria-hidden="true" className="size-4" />
              </button>
            ) : (
              <span />
            )}
          </div>
        ))}
        {f.rates.length < 8 ? (
          <button type="button" data-part="add-rate" onClick={() => u("rates", [...f.rates, { fromQty: "", rate: "" }])} className="jb-press min-h-11 self-start rounded-lg border border-edge bg-transparent px-4 text-[15px] font-semibold text-ink">
            {t("jobs.sell.w.add")}
          </button>
        ) : null}
      </fieldset>
      <Fld label={t("jobs.sell.w.until.l")} hint={t("jobs.sell.w.until.hint")}>
        <input type="date" aria-label={t("jobs.sell.w.until.l")} aria-invalid={inv("goodUntil") ? true : undefined} value={f.goodUntil} onChange={(e) => u("goodUntil", e.target.value)} className={inputCls} />
      </Fld>
    </>
  );
}

function MoreFields({ style, form, set, t, base, entry, live }: { style: SellStyle; form: SellForm[SellStyle]; set: (f: SellForm[SellStyle]) => void; t: Say; base: string; entry: SellEntry | null; live: boolean }) {
  const u = (k: string, v: unknown) => set({ ...form, [k]: v } as SellForm[SellStyle]);
  return (
    <MoreBox title={t("jobs.sell.more")} sub={t(`jobs.sell.more.${style}`)}>
      {style === "products" ? (
        <p className="m-0 text-[14px] leading-snug text-muted">
          {live ? (
            <Link href={entry ? `${base}/catalogue/${entry.id}` : `${base}/catalogue/new`} prefetch={false} className="font-semibold text-brand-text underline underline-offset-4">
              {t("jobs.sell.p.photos")}
            </Link>
          ) : (
            t("jobs.sell.p.photos.soon")
          )}
        </p>
      ) : null}
      {style === "services" ? (
        <>
          <label className="flex items-center gap-3 text-[15px] text-ink">
            <input type="checkbox" checked={(form as SellForm["services"]).priceFrom} onChange={(e) => u("priceFrom", e.target.checked)} className="size-6 accent-brand-text" />
            {t("jobs.sell.s.from")}
          </label>
          <label className="flex flex-col gap-1.5 text-[15px] text-ink">
            {t("jobs.sell.s.place")}
            <select value={(form as SellForm["services"]).place} onChange={(e) => u("place", e.target.value)} className={inputCls}>
              <option value="">{t("jobs.sell.s.place.none")}</option>
              {PLACE_WORDS.map((p) => (
                <option key={p} value={p}>
                  {t(`jobs.sell.place.${p}`)}
                </option>
              ))}
            </select>
          </label>
        </>
      ) : null}
      {style === "properties" ? (
        <label className="flex flex-col gap-1.5 text-[15px] text-ink">
          {t("jobs.sell.r.note")}
          <input type="text" maxLength={200} data-voice="allow" value={(form as SellForm["properties"]).note} onChange={(e) => u("note", e.target.value)} placeholder={NOTE_EXAMPLE} className={nameBox} />
        </label>
      ) : null}
      {style === "courses" ? (
        <label className="flex flex-col gap-1.5 text-[15px] text-ink">
          {t("jobs.sell.c.description")}
          <input type="text" maxLength={200} data-voice="allow" value={(form as SellForm["courses"]).description} onChange={(e) => u("description", e.target.value)} className={nameBox} />
        </label>
      ) : null}
      {style === "courses" || style === "pricelist" ? <p className="m-0 text-[14px] leading-snug text-muted">{t(`jobs.sell.more.${style}.help`)}</p> : null}
    </MoreBox>
  );
}

/**
 * THE WORK SHEET (one lazy chunk; a bottom sheet on the phone, a side panel from 768 px): Say it (a box and the app's own microphone), the add/change form in plain sentences with the choices inside (max 4 choices, the rest under More choices), the "I understood" card
 * (nothing is saved until Save) and the answer to Photos / Sheet in test mode. Every save goes through `actions.save`, which for a product of a real workspace is the OLD catalogue form's save.
 */
export default function SellWork({ style, work, words, base, actions, live, ownerPrice, paths, targets = [], entries: have = [], examples, onClose, onSaved, onRemoved, priceListHref = null, ownLists = false, item = false }: { /** a business type with `photo_items` */ item?: boolean; /** no catalogue: everything goes into one of the owner's lists (its first one is made with the first item) */ ownLists?: boolean; /** the price list import (rates by quantity, for quotes): reached from "Import a sheet" (owner's walkthrough, 23 Dec) */ priceListHref?: string | null; /** the Say it example and the name placeholder of this business type (lib/sell/examples.json; the name and price as "Example: ..." from lib/examples); absent = the style's own */ examples?: SellExamples; style: SellStyle; work: Work; words: Words; base: string; actions: SellActions; live: boolean; ownerPrice: boolean; /** what the shop has already: a name that is there is said before it is saved again */ entries?: readonly SellEntry[]; /** the owner's own lists an import can go into (the lists feature); none = the catalogue only */ targets?: ImportTarget[]; paths: { photos: string | null; sheet: string | null }; onClose: () => void; onSaved: (e: SellEntry) => void; onRemoved?: (id: string) => void }) {
  const t = makeT(words);
  void paths;
  const dialogRef = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLTextAreaElement>(null);
  /** A real workspace (not the test mode) reads talk, photos and sheets with the assistant's reading call, for every style but products (the catalogue has its own photo page and its closed-word Say it). */
  const reading = live && style !== "products";
  /** A real saree shop's "Import a sheet": the list is read in the browser (Excel, CSV) or by the reading call (PDF, photo), shown as a table to check, then added one by one like a typed saree. */
  const importing = live && style === "products";
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  // where the list goes: the catalogue (sarees) or one of the owner's lists; with only the catalogue there is nothing to choose
  const [firstList] = useState(() => newEntryId());
  const made = useRef<ImportTarget | null>(null);
  const [target, setTarget] = useState<string>(ownLists ? (targets.length === 0 ? firstList : targets.length === 1 ? targets[0].id : "") : targets.length === 0 ? "catalogue" : "");
  const choices = [...(ownLists ? [] : [{ id: "catalogue", name: t("jobs.sell.imp.target.catalogue") }]), ...targets.map((x) => ({ id: x.id, name: x.name }))];
  /** The chosen list; for a shop that has none yet, its first list is made now ("Your products"), once: the same id again is a retry. null = it could not be made, and the sheet says why. */
  async function chosenList(): Promise<ImportTarget | null> {
    const there = targets.find((x) => x.id === target) ?? made.current;
    if (there || !ownLists || target !== firstList || !actions.createList) return there;
    const r = await actions.createList({ id: firstList, name: t("wls.products"), kind: "products" });
    if (!r.ok) {
      refused({ error: t(`wls.err.${r.error}`), mfa: r.error === "step_up_required" });
      return null;
    }
    made.current = targetOf(r.data);
    return made.current;
  }
  const [looked, setLooked] = useState<Looked>(new Map());
  const low = (name: string) => name.trim().toLowerCase();
  const inCatalogue = live && !ownLists && style === "products";
  /** The item of this name that is there already: in the catalogue a second one would be made, in a list of the owner's own the item is changed. */
  const knownOf = (name: string, map: Looked = looked): ImportRow["known"] => {
    const row = map.get(low(name));
    if (ownLists) return row ? { price: row.price, updates: true } : null;
    if (!inCatalogue || name.trim() === "") return null;
    const e = have.find((x) => x.style === "products" && low(x.name) === low(name)); // (one that was just saved here)
    if (e?.style === "products") return { price: e.pricePaise === null ? null : e.pricePaise / 100, updates: false };
    return row ? { price: row.price, updates: false } : null;
  };
  /** Looks up names in the list they will go into, or in the whole catalogue; null = it could not be read (the sheet says why), and nothing is added on a guess. */
  async function lookUp(list: { id: string; priceKey: string | null } | null | undefined, names: string[], from: Looked = looked): Promise<Looked | null> {
    const ask = [...new Set(names.map((n) => n.trim()))].filter((n) => n !== "" && !from.has(low(n)));
    const map = new Map(from);
    if (ask.length > 0 && ownLists && list && actions.knownRows) {
      const r = await actions.knownRows(list.id, ask);
      if (!r.ok) return refused(r), null;
      for (const n of ask) map.set(low(n), false);
      for (const row of r.data) {
        const paise = list.priceKey ? row.cells[list.priceKey] : null;
        map.set(low(row.name), { price: typeof paise === "number" ? paise / 100 : null });
      }
    } else if (ask.length > 0 && inCatalogue && actions.knownItems) {
      const r = await actions.knownItems(ask);
      if (!r.ok) return refused(r), null;
      for (const n of ask) map.set(low(n), false);
      for (const x of r.data) map.set(low(x.name), { price: x.pricePaise === null ? null : x.pricePaise / 100 });
    }
    setLooked(map);
    return map;
  }
  const withKnown = (rows: readonly ImportRow[], added: ReadonlySet<string> = new Set(), map: Looked = looked) => restatus(rows.map((r) => (r.said ? { ...r, known: knownOf(r.name, map) } : r)), added);
  /** A name that was typed into a said row since: what is there already is said before anything is saved. True = go on. */
  async function namesChecked(v: Extract<View, { v: "import" }>): Promise<boolean> {
    const names = v.rows.filter((r) => r.said && r.status === "ok").map((r) => r.name);
    if (names.every((n) => looked.has(low(n)))) return true;
    const map = await lookUp(targets.some((x) => x.id === v.list?.id) ? v.list : null, names);
    if (!map) return false;
    const rows = withKnown(v.rows, new Set(v.added ?? []), map);
    const now = rows.find((r) => r.known && !v.rows.find((x) => x.id === r.id)?.known);
    if (!now) return true;
    setView({ ...v, rows });
    setError(`${now.name.trim()}: ${knownText(now, t) || t("jobs.sell.imp.s.exists")}`);
    return false;
  }
  const saveIds = useRef(new Map<string, string>());
  // the id of a NEW entry is minted ONCE per opening of the sheet: a retry after a failure sends the same id (the API never makes a second row)
  const [freshId] = useState(() => newEntryId());
  const eg = examples ?? { say: SAY_EXAMPLE[style], name: NAME_EXAMPLE[style] };
  const [view, setView] = useState<View>(() => (work.kind === "say" ? { v: "say" } : work.kind === "edit" && style === "pricelist" && !isEntryId(work.entry.id) ? { v: "uploaded", entry: work.entry } : work.kind === "edit" ? { v: "form", id: work.entry.id, fresh: null, form: formOf(work.entry), prior: work.entry, hint: null } : work.kind === "add" ? { v: "form", id: null, fresh: freshId, form: structuredClone(EMPTY[style]), prior: null, hint: null } : work.kind === "read" && (reading || importing) ? { v: "pick", from: work.from } : { v: "message", text: "", href: null }));
  const [text, setText] = useState("");
  const [again, setAgain] = useState(""); // what the reading left out, one part a line: after Save it goes back into the box
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mfa, setMfa] = useState(false);
  const [bad, setBad] = useState<Refusal | null>(null);
  const [removing, setRemoving] = useState(false);

  useEffect(() => {
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    dialogRef.current?.focus();
    return () => {
      document.body.style.overflow = prev;
    };
  }, []);

  // "Take photos" / "Import a sheet" in test mode: the made-up reading comes back as the same "I understood" card
  useEffect(() => {
    if (work.kind !== "read" || reading || importing) return;
    let live_ = true;
    void actions.readSheet(style, work.from).then((r) => {
      if (!live_) return;
      setView(r.ok ? { v: "understood", entries: r.data.entries, text: null, notes: [] } : { v: "message", text: r.error, href: null });
    });
    return () => {
      live_ = false;
    };
  }, [actions, style, work, reading, importing]);

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key !== "Tab" || !dialogRef.current) return;
    const items = [...dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => el.offsetParent !== null || el === document.activeElement);
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === dialogRef.current)) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  /** A refusal of the server as the sheet shows it: the sentence, and (a price change needs the second step) the way to Security. */
  function refused(r: { error: string; mfa?: boolean }) {
    setError(r.error);
    setMfa(r.mfa === true);
  }

  const viewList = (l: ImportTarget | null | undefined) => ({ id: l?.id ?? target, name: l?.name ?? t("wls.products"), priceKey: l?.priceKey ?? null, categoryKey: l?.categoryKey ?? null, choices: l?.categoryChoices ?? [], fill: "" });

  async function say(e?: React.FormEvent) {
    e?.preventDefault();
    if (text.trim().length < 3) {
      setError(t("jobs.sell.say.err"));
      return;
    }
    setBusy(true);
    setError(null);
    setMfa(false);
    setAgain("");
    if (reading) {
      // a real workspace: the assistant reads the owner's own words (any language), up to 20 drafts and plain notes; nothing is saved
      const r = await actions.read(style, { kind: "talk", text });
      setBusy(false);
      if (!r.ok) return refused(r);
      const out = leftParts(text, r.data.entries, r.data.left);
      const words = out.join(", ");
      if (r.data.entries.length === 0) return setError(words ? `${t("jobs.sell.say.apart")} ${t("jobs.sell.say.left", { words })}` : `${t(r.data.unclear ? "jobs.sell.u.unclear" : "jobs.sell.u.none")} ${t("jobs.sell.say.apart")}`);
      setAgain(out.join("\n"));
      setView({ v: "understood", entries: r.data.entries, text, notes: r.data.notes, left: words });
      return;
    }
    const r = await actions.understand(style, text);
    setBusy(false);
    if (!r.ok) {
      setError(r.error);
      return;
    }
    if (r.data.many) {
      // several products in one breath: the table to check that a price list uses, with one question for all prices; nothing is saved before Add
      const { items, left: out, again: back } = r.data.many;
      if (items.length === 0) return setError(`${t("jobs.sell.say.apart")} ${t("jobs.sell.say.left", { words: out.join(", ") })}`);
      const list = ownLists ? targets.find((x) => x.id === target) : undefined;
      const rows = items.map(({ form: p, left: l, fullName: whole }): ImportRow => {
        const count = /^\d+$/.test(p.count) ? Number(p.count) : null;
        const colours = p.colours.map((c) => t(`catalogue.colour.${c}`)).join(", ");
        const lost = [l, ownLists && !p.colours.every((c) => p.name.toLowerCase().includes(c)) ? colours : ""].filter(Boolean).join(", "); // (a list of the owner's own has no colour column)
        return { id: newEntryId(), said: true, name: p.name.trim(), priceText: p.price, price: null, count, colour: null, colours: p.colours, stock: p.stock, status: "ok", askPrice: true, heard: true, together: true, max: ownLists ? LIST_MAX_RUPEES : item ? ITEM_MAX_RUPEES : undefined, fullName: whole, fullPrice: p.price, note: [ownLists ? "" : colours, count === null ? "" : list && !list.quantityKey ? t("jobs.sell.imp.no_count", { n: count }) : t("jobs.sell.stock.in", { n: count }), lost ? t("jobs.sell.say.left", { words: lost }) : ""].filter(Boolean).join(" · ") || null };
      });
      setBusy(true);
      const map = await lookUp(list, rows.map((x) => x.name), new Map()); // (afresh: another list may be chosen now)
      setBusy(false);
      if (!map) return;
      setAgain(back.join("\n"));
      setView({ v: "import", said: text.trim(), left: out.join(", "), rows: withKnown(rows, new Set(), map), file: "", cut: false, saved: 0, ...(ownLists ? { listLater: true as const, list: viewList(list) } : {}) });
      return;
    }
    if (r.data.several) return setError(t("jobs.sell.say.one")); // (what was said stays in the box)
    const left = r.data.left ?? "";
    const fullName = r.data.fullName ?? null;
    const f = r.data.form as { name: string };
    if (f.name.trim() === "") {
      setError(t("jobs.sell.u.none"));
      return;
    }
    if (ownLists) {
      const p = r.data.form as SellForm["products"];
      const count = /^\d+$/.test(p.count) ? Number(p.count) : null;
      const list = targets.find((x) => x.id === target);
      const row: ImportRow = { id: "said", said: true, name: p.name.trim(), priceText: p.price, price: null, count, colour: null, status: "ok", askPrice: true, heard: p.price !== "", max: LIST_MAX_RUPEES, fullName, fullPrice: p.price, note: [count === null ? "" : list && !list.quantityKey ? t("jobs.sell.imp.no_count", { n: count }) : t("jobs.sell.stock.in", { n: count }), left ? t("jobs.sell.say.left", { words: left }) : ""].filter(Boolean).join(" · ") || null };
      setBusy(true);
      const map = await lookUp(list, [row.name], new Map());
      setBusy(false);
      if (!map) return;
      setView({ v: "import", listLater: true, said: text.trim(), rows: withKnown([row], new Set(), map), file: "", cut: false, saved: 0, list: viewList(list) });
      return;
    }
    if (inCatalogue) {
      setBusy(true);
      const map = await lookUp(null, [f.name], new Map());
      setBusy(false);
      if (!map) return;
    }
    const built = buildEntry(style, freshId, r.data.form, null, ownerPrice, item);
    const noPrice = style === "products" && ((r.data.form as SellForm["products"]).price === "" || !ownerPrice); // no sure price: the form asks, the card never says "I understood". An Admin's price is kept only as a range, so the card could not show it: the form asks about it
    if (built.ok && !noPrice) setView({ v: "understood", entries: [built.entry], text, notes: [], left, fullName, fullPrice: heardPrice(style, r.data.form) });
    else {
      // an amount that cannot be saved is not asked: it stands in its field with the reason
      const problem = priceProblem(style, r.data.form, item);
      if (problem) {
        setBad({ ok: false, code: problem.field, field: problem.field });
        setError(problemText(problem));
      } else if (!built.ok) setBad(built);
      const sure = !problem && heardPrice(style, r.data.form) !== "";
      setView({ v: "form", id: null, fresh: freshId, form: problem ? r.data.form : withoutPrice(style, r.data.form), prior: null, hint: t("jobs.sell.u.more"), said: text.trim(), left, fullName, fullPrice: heardPrice(style, r.data.form), heard: sure ? r.data.form : null });
    }
  }

  const problemText = (p: PriceProblem) => (p.why === "too_cheap" || p.why === "too_dear" ? t(`jobs.sell.imp.s.${p.why}`, { max: style === "properties" ? bigMoneyText(p.max) : rupeeText(p.max) }) : t(`jobs.sell.err.${p.why === "price" ? p.field : p.why}`));

  /** A photo or a sheet of the owner's: it goes up through the assistant's file route (kept 24 hours), then the reading call asks for the drafts. */
  async function pickList(file: File) {
    const name = file.name.toLowerCase();
    if (file.size <= 0) return setError(t("jobs.sell.file.empty"));
    if (file.size > MAX_FILE_BYTES) return setError(t("jobs.sell.file.size"));
    setBusy(true);
    setError(null);
    setMfa(false);
    const into = targets.find((x) => x.id === target) ?? made.current;
    if (into) return pickIntoList(file, into);
    // (a shop with no list yet: read here, like a price list for the catalogue; its first list is made when the rows are added)
    let parsed: Parsed | null = null;
    let readBy: "ai_vision" | "text_layer" | null = null;
    let unreadable = false;
    try {
      if (/\.(csv|tsv|txt)$/.test(name) || file.type.startsWith("text/")) parsed = parseSheetText(await file.text());
      else if (name.endsWith(".xlsx")) parsed = rowsFromCells(await xlsxCells(await file.arrayBuffer()));
      else if (name.endsWith(".xls")) {
        setBusy(false);
        return setError(t("jobs.sell.imp.err.xls"));
      }
    } catch {
      setBusy(false);
      return setError(t("jobs.sell.imp.err.unreadable"));
    }
    if (parsed === null) {
      // a PDF or a photo of the list: the reading call (the price-list reading: name and rate) turns it into the same rows
      const kind = fileKindOf(file.name, file.type);
      if (kind !== "image" && kind !== "pdf") {
        setBusy(false);
        return setError(t("jobs.sell.file.type"));
      }
      const up = await postSellFile(base, file);
      if (!up.ok) {
        setBusy(false);
        return setError(t(`jobs.sell.file.${up.error}`));
      }
      // the products reading (C1, 26 Nov 2026): every draft comes back with how sure the reading is; the table shows them all and marks the unsure ones
      const r = await actions.readProducts(up.fileId);
      if (!r.ok) {
        setBusy(false);
        return setError(r.error);
      }
      parsed = rowsFromDrafts(r.data.drafts);
      if (r.data.notes.some((n) => n.code === "too_many")) parsed = { ...parsed, cut: true };
      readBy = r.data.readBy;
      unreadable = r.data.unclear || r.data.notes.some((n) => n.code === "unreadable");
    }
    setBusy(false);
    if (parsed.error) return setError(t(parsed.error === "empty" ? "jobs.sell.imp.err.empty" : "jobs.sell.imp.err.no_rows"));
    const rows = ownLists ? restatus(parsed.rows.map((x) => ({ ...x, max: LIST_MAX_RUPEES, optionalPrice: !x.askPrice, note: x.note ?? (x.count !== null ? t("jobs.sell.stock.in", { n: x.count }) : null) }))) : item ? restatus(parsed.rows.map((x) => ({ ...x, max: ITEM_MAX_RUPEES }))) : parsed.rows;
    setView({ v: "import", rows, file: file.name, cut: parsed.cut, saved: 0, reading: readBy, unreadable, ...(ownLists ? { listLater: true, list: viewList(null) } : {}) });
  }

  /** Into one of the owner's own lists: the file (Excel, CSV, PDF or a photo) goes up, the list's reading matches its columns, and the same check table shows name and price; the other cells it matched are kept as read. */
  async function pickIntoList(file: File, into: ImportTarget) {
    setBusy(false);
    if (!actions.previewList) return setError(t("jobs.sell.imp.err.no_read"));
    const kind = fileKindOf(file.name, file.type);
    if (kind === null) return setError(t("jobs.sell.file.type"));
    if (/\.xls$/i.test(file.name)) return setError(t("jobs.sell.imp.err.xls"));
    if (file.size <= 0) return setError(t("jobs.sell.file.empty"));
    if (file.size > MAX_FILE_BYTES) return setError(t("jobs.sell.file.size"));
    setBusy(true);
    setError(null);
    setMfa(false);
    const up = await postSellFile(base, file);
    if (!up.ok) {
      setBusy(false);
      return setError(t(`jobs.sell.file.${up.error}`));
    }
    const r = await actions.previewList(into.id, up.fileId);
    setBusy(false);
    if (!r.ok) return setError(r.error);
    if (r.data.rows.length === 0) return setError(t(r.data.unclear ? "jobs.sell.imp.err.unclear" : "jobs.sell.imp.err.no_rows"));
    const photo = kind === "image" || kind === "pdf"; // (read, not exact: every price is asked, all in one question)
    const rows: ImportRow[] = r.data.rows.map((x, i) => {
      const paise = into.priceKey ? x.cells[into.priceKey] : null;
      const cells = { ...x.cells };
      if (into.priceKey) delete cells[into.priceKey];
      const others = photo ? (into.otherPrices ?? []).flatMap((c) => (typeof cells[c.key] === "number" ? [`${c.label} ${rupeeText(Number(cells[c.key]))}`] : [])) : [];
      const category = into.categoryKey && typeof x.cells[into.categoryKey] === "string" ? String(x.cells[into.categoryKey]) : "";
      return { id: `l${i}`, name: x.name, priceText: typeof paise === "number" ? String(paise / 100) : "", price: null, count: null, colour: null, status: "ok", cells, optionalPrice: true, max: LIST_MAX_RUPEES, ...(photo && (typeof paise === "number" || others.length > 0) ? { heard: true, together: true, askPrice: true, others: others.join(" · ") || null, priceLabel: into.priceLabel } : {}), note: [category, ...others].filter(Boolean).join(" · ") || null };
    });
    setView({ v: "import", rows: restatus(rows), file: file.name, cut: r.data.rows.length >= 1000, saved: 0, list: { id: into.id, name: into.name, priceKey: into.priceKey, categoryKey: into.categoryKey, choices: into.categoryChoices, fill: "" } });
  }

  /** Save the ready rows into the chosen list in ONE call (all or nothing): the rows' own cells, the price as paise, and the Category given to rows that have none. */
  async function addToList(view: Extract<View, { v: "import" }>) {
    if (!view.list || !actions.commitList) return;
    const ready = view.rows.filter((r) => r.status === "ok");
    setBusy(true);
    setError(null);
    setMfa(false);
    if (view.said && !(await namesChecked(view))) return setBusy(false);
    // (the first list of a shop is made only now, with its first items)
    const into = view.listLater ? await chosenList() : null;
    if (view.listLater && !into) return setBusy(false);
    const list = into ? { ...view.list, id: into.id, name: into.name, priceKey: into.priceKey } : view.list;
    const rows = ready.map((r) => {
      const cells: Record<string, string | number | boolean | null> = { ...(r.cells ?? {}) };
      if (list.priceKey && r.price !== null) cells[list.priceKey] = Math.round(r.price * 100); // (to the paisa: "12.50" stays 12.50)
      if (into?.quantityKey && r.count !== null) cells[into.quantityKey] = r.count;
      if (list.categoryKey && list.fill !== "" && (cells[list.categoryKey] === undefined || cells[list.categoryKey] === null || cells[list.categoryKey] === "")) cells[list.categoryKey] = list.fill;
      return { name: r.name.trim(), cells };
    });
    const r = await actions.commitList(list.id, rows);
    setBusy(false);
    if (!r.ok) return refused(r);
    const names = new Set([...(view.added ?? []), ...ready.map((x) => x.name.trim().toLowerCase())]);
    const left = restatus(view.rows.filter((x) => x.status !== "ok"), names);
    if (allDone(left)) return finish();
    setView({ ...view, list, rows: left, added: [...names], saved: view.saved + r.data.created + r.data.updated });
  }

  /** The ready rows, one by one, each as the form of a typed saree (the same save, the same refusals); a refusal stops the run and keeps what is left on the screen. */
  async function addImported(rows: ImportRow[], addedBefore: string[]) {
    const ready = rows.filter((r) => r.status === "ok");
    setBusy(true);
    setError(null);
    setMfa(false);
    if (view.v === "import" && view.said && !(await namesChecked(view))) return setBusy(false);
    let left = rows;
    let saved = 0;
    const names = new Set(addedBefore);
    let kept: Kept = (view.v === "import" ? view.kept : undefined) ?? { photos: null, noCount: false };
    for (const row of ready) {
      setProgress({ done: saved, total: ready.length });
      const id = saveIds.current.get(row.id) ?? newEntryId();
      saveIds.current.set(row.id, id);
      const form: SellForm["products"] = { name: row.name.trim(), price: String(row.price ?? ""), colours: row.colours?.length ? [...row.colours] : row.colour ? [row.colour] : item ? [] : ["multi"], stock: row.stock ?? "in_stock", count: row.count === null ? "" : String(row.count) };
      const r = await actions.save("products", null, form, { freshId: id, ...(item ? {} : { fabric: fabricIn(row.name) }) });
      if (!r.ok) {
        setBusy(false);
        setProgress(null);
        setView((v) => (v.v === "import" ? { ...v, kept, rows: restatus(left, names), added: [...names], saved: v.saved + saved } : v));
        return refused(r);
      }
      onSaved(r.data.entry);
      kept = { photos: r.data.photosPath ? { path: "/catalogue", many: true } : kept.photos, noCount: kept.noCount || r.data.note === "count" };
      names.add(row.name.trim().toLowerCase());
      left = left.filter((x) => x.id !== row.id);
      saved++;
    }
    setBusy(false);
    setProgress(null);
    const rest = restatus(left, names);
    if (saved > 0 && allDone(rest)) return finish(kept);
    setView((v) => (v.v === "import" ? { ...v, kept, rows: rest, added: [...names], saved: v.saved + saved } : v));
  }

  async function pick(file: File | undefined, from: "photos" | "sheet") {
    if (!file) return;
    if (importing) return pickList(file);
    const kind = fileKindOf(file.name, file.type);
    if (kind === null || (kind !== "image" && kind !== "pdf" && kind !== "sheet")) return setError(t("jobs.sell.file.type"));
    if (file.size <= 0) return setError(t("jobs.sell.file.empty"));
    if (file.size > MAX_FILE_BYTES) return setError(t("jobs.sell.file.size"));
    setBusy(true);
    setError(null);
    setMfa(false);
    const up = await postSellFile(base, file);
    if (!up.ok) {
      setError(t(`jobs.sell.file.${up.error}`));
      return setBusy(false);
    }
    const fileId = up.fileId;
    const r = await actions.read(style, { kind: from === "photos" ? "photo" : "sheet", fileId });
    setBusy(false);
    if (!r.ok) return refused(r);
    if (r.data.entries.length === 0) return setError(t(r.data.unclear ? "jobs.sell.u.unclear" : "jobs.sell.u.none"));
    setView({ v: "understood", entries: r.data.entries, text: null, notes: r.data.notes, photo: kind !== "sheet" });
  }

  /** "25 kg", "100": the price is for all of it, so a unit alone would make it wrong. The owner writes the price of one. */
  const wholeAmount = (e: SellEntry): boolean => e.style === "pricelist" && e.unit === null && e.whole === true;
  /** A price that came from the owner's words, a photo or a PDF is a question until they answer it; one that cannot be saved is not asked, its reason is shown. */
  const asks = (e: SellEntry): boolean => view.v === "understood" && (view.text !== null || view.photo === true) && !wholeAmount(e) && priceProblem(style, formOf(e), item) === null && !(view.yes ?? []).includes(e.id) && heardPrice(style, formOf(e)) !== "";
  /** The catalogue has one of this name and the owner has not asked for a second one. */
  const there = (e: SellEntry): boolean => view.v === "understood" && !(view.second ?? []).includes(e.id) && Boolean(knownOf(e.name));
  /** One question for all prices, not one per row: every name and price stands in full in the list above it, and each row has its Change. */
  const asksAll = view.v === "understood" && view.entries.filter(asks).length > 1;
  const reasonOf = (e: SellEntry): string => {
    const p = priceProblem(style, formOf(e), item);
    return p ? problemText(p) : "";
  };
  /** Why a price-list draft waits for its unit: the sheet's own word when we do not know it, else nothing was said. "" = it has one. */
  const unitReason = (e: SellEntry): string => (e.style !== "pricelist" || e.unit !== null ? "" : wholeAmount(e) ? t("jobs.sell.u.unit_amount", { word: e.unitSaid ?? "" }) : e.unitSaid ? t("jobs.sell.u.unit_said", { word: e.unitSaid }) : t("jobs.sell.err.unit"));
  /** The rows that came without a unit we know, by the word that was there ("" = none): one choice for each word, still there with its value until Save. */
  const unitWords = view.v === "understood" ? [...new Set(view.entries.flatMap((e) => (e.style === "pricelist" && e.unitSaid !== undefined && !wholeAmount(e) ? [e.unitSaid.toLowerCase()] : [])))] : [];
  const saidUnit = (e: SellEntry, word: string): e is PriceEntry => e.style === "pricelist" && e.unitSaid?.toLowerCase() === word;
  /** One draft of the card in the form; a heard price that was not confirmed is left out, for the owner to type. */
  function changeOne(e: SellEntry) {
    if (view.v !== "understood") return;
    const form = formOf(e);
    setView({ v: "form", id: null, fresh: e.id, form: asks(e) || wholeAmount(e) ? withoutPrice(style, form) : form, prior: null, hint: unitReason(e) || null, said: view.text, left: view.left, fullName: view.fullName, fullPrice: view.fullPrice, back: view.entries.filter((x) => x.id !== e.id), card: { text: view.text, yes: view.yes ?? [], photo: view.photo, notes: view.notes, second: view.second } });
  }

  /** What the form cannot say of the entry being changed: a course's seats are the owner's own count (kept unless the total changed). */
  const extraOf = (v: Extract<View, { v: "form" }>): SaveExtra => ({ ...(v.fresh ? { freshId: v.fresh } : {}), ...(v.prior?.style === "courses" ? { course: { seats: v.prior.seats, total: v.prior.total } } : {}) });

  async function saveForm() {
    if (view.v !== "form") return;
    const built = buildEntry(style, view.id ?? view.fresh ?? "draft", view.form, view.prior, ownerPrice, item);
    if (!built.ok) {
      setBad(built);
      setError(t(`jobs.sell.err.${built.code}`));
      return;
    }
    setBad(null);
    setBusy(true);
    setError(null);
    setMfa(false);
    const called = (view.form as { name?: string }).name ?? "";
    if (inCatalogue && view.id === null && view.said && !looked.has(low(called))) {
      const map = await lookUp(null, [called]);
      if (!map || (knownOf(called, map) && !knownOf(called))) {
        setBusy(false);
        return map ? setError(t("jobs.sell.imp.known_form")) : undefined;
      }
    }
    const r = await actions.save(style, view.id, view.form, extraOf(view));
    setBusy(false);
    if (!r.ok) return refused(r);
    onSaved(r.data.entry);
    const kept: Kept = { photos: r.data.photosPath ? { path: r.data.photosPath, many: false } : null, noCount: r.data.note === "count" };
    if (again !== "" && !(view.back && view.back.length > 0)) finish(kept);
    else if (view.back && view.back.length > 0) setView({ v: "understood", entries: view.back, text: view.card?.text ?? null, notes: view.card?.notes ?? [], yes: view.card?.yes, second: view.card?.second, photo: view.card?.photo, left: view.left });
    else if (kept.photos || kept.noCount) setView({ v: "done", entry: r.data.entry, photosPath: r.data.photosPath, note: r.data.note === "count" });
    else if (view.fresh && view.card?.text) finish();
    else onClose();
  }

  /** All that was understood is saved. Words that were left out go back into the box, so the owner only has to correct them. */
  function finish(saved?: Kept) {
    if (again === "") return onClose();
    setText(again);
    setAgain("");
    setView({ v: "say", again: true, ...(saved && (saved.photos || saved.noCount) ? { saved } : {}) });
  }

  /** Every row is added (a name that came twice is not waiting for anything) and words wait for the box. */
  const allDone = (rest: readonly ImportRow[]): boolean => again !== "" && rest.every((r) => r.status === "duplicate" || r.status === "exists");

  /** Save the drafts one by one with the id each already has (a retry sends the same ids). A draft that is not complete yet (no price: it is never guessed) stays on the card for the owner to finish with Change. */
  async function saveAll(entries: SellEntry[], notes: SellNote[]) {
    setBusy(true);
    setError(null);
    setMfa(false);
    let left = entries;
    let last: Extract<View, { v: "done" }> | null = null; // what was saved without a photo or without its count: said before the sheet closes
    for (const entry of entries) {
      if (!buildEntry(style, entry.id, formOf(entry), null, ownerPrice, item).ok) continue;
      const r = await actions.save(style, null, formOf(entry), { freshId: entry.id });
      if (!r.ok) {
        setBusy(false);
        setView((v) => (v.v === "understood" ? { ...v, entries: left, notes } : v));
        return refused(r);
      }
      onSaved(r.data.entry);
      if (r.data.photosPath || r.data.note === "count") last = { v: "done", entry: r.data.entry, photosPath: r.data.photosPath, note: r.data.note === "count" };
      left = left.filter((x) => x.id !== entry.id);
    }
    setBusy(false);
    if (left.length === 0 && last && again === "") return setView(last);
    if (left.length === 0) return finish(last ? { photos: last.photosPath ? { path: last.photosPath, many: false } : null, noCount: last.note } : undefined);
    setView((v) => (v.v === "understood" ? { ...v, entries: left, notes: [] } : v));
    setError(t("jobs.sell.u.left"));
  }

  async function remove() {
    if (view.v !== "form" || !view.id) return;
    if (!removing) return setRemoving(true);
    setBusy(true);
    setError(null);
    setMfa(false);
    const r = await actions.remove(style, view.id);
    setBusy(false);
    if (!r.ok) return refused(r);
    onRemoved?.(r.data.id);
    onClose();
  }

  // where it goes, when there is more than one place
  const chooser =
    importing && choices.length > 1 ? (
      <div role="radiogroup" aria-label={t("jobs.sell.imp.target.title")} data-part="import-target" className="flex flex-col gap-2">
          <p className="m-0 text-[15px] font-bold text-ink">{t("jobs.sell.imp.target.title")}</p>
          <div className="flex flex-wrap gap-2">
            {choices.map((o) => (
              <button key={o.id} type="button" role="radio" aria-checked={target === o.id} onClick={() => setTarget(o.id)} className={`min-h-11 rounded-md border px-4 text-[15px] font-semibold ${target === o.id ? "border-ink bg-ink text-bg" : "border-edge bg-surface text-ink"}`}>
                {o.name}
              </button>
            ))}
          </div>
          {target === "" ? <p className="m-0 text-[14px] text-muted">{t("jobs.sell.imp.target.choose")}</p> : null}
        </div>
    ) : null;

  const title = view.v === "say" ? t("jobs.sell.say.title") : view.v === "understood" ? t("jobs.sell.u.title") : view.v === "form" ? t(`jobs.sell.style.${style}.${view.id && view.prior ? "edit" : "add"}`) : view.v === "done" ? t("jobs.sell.done") : view.v === "pick" ? t(view.from === "photos" && (ownLists || style !== "products") ? "jobs.sell.photos.list.title" : `jobs.sell.${view.from}.title`) : view.v === "import" ? t("jobs.sell.imp.title") : view.v === "uploaded" ? t("jobs.sell.style.pricelist.title") : t("jobs.sell.fill.title");

  return (
    <div data-part="sell-work" className="fixed inset-0 z-[85] flex items-end justify-center md:items-stretch md:justify-end">
      <button type="button" tabIndex={-1} aria-hidden="true" onClick={onClose} className="sl-veil absolute inset-0 cursor-default border-0 bg-black/45 p-0" />
      <div ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="sell-title" tabIndex={-1} onKeyDown={onKeyDown} className="sl-sheet relative flex max-h-[92dvh] w-full flex-col overflow-hidden rounded-t-xl bg-surface text-ink shadow-[var(--v2-shadow)] outline-none md:max-h-none md:w-[520px] md:max-w-full md:rounded-l-xl md:rounded-tr-none">
        <span aria-hidden="true" className="mx-auto mt-2 h-1.5 w-10 shrink-0 rounded-full bg-edge opacity-70 md:hidden" />
        <header className="flex items-center justify-between gap-3 px-4 pb-2 pt-2 md:px-5 md:pt-4">
          <h2 id="sell-title" tabIndex={-1} className="m-0 outline-none font-display text-[22px] font-bold leading-tight text-ink">
            {title}
          </h2>
          <button type="button" data-action="close" onClick={onClose} aria-label={t("jobs.sell.close")} className="jb-press grid size-11 shrink-0 place-items-center rounded-full bg-surface-2 text-ink">
            <X aria-hidden="true" className="size-5" />
          </button>
        </header>
        <div data-part="sell-scroll" className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto overscroll-contain px-4 pb-8 pt-2 md:px-5">
          {view.v === "say" ? (
            <form onSubmit={(e) => void say(e)} data-part="say" className="flex flex-col gap-2.5">
              {ownLists ? chooser : null}
              <label htmlFor="sell-say" className="text-[15px] font-bold leading-snug text-ink">
                {t("jobs.sell.say.label")}
              </label>
              {view.again ? (
                <p role="status" data-part="say-again" className="m-0 text-[15px] font-semibold leading-snug text-amber-text">
                  {t("jobs.sell.say.again")} {t("jobs.sell.say.apart")}
                </p>
              ) : null}
              {view.saved ? (
                <div role="status" data-part="say-saved" className="flex flex-col gap-1 rounded-xl bg-[var(--jb-info-soft)] px-3.5 py-3 text-[14px] leading-snug text-ink">
                  {view.saved.photos ? (
                    <p className="m-0">
                      {t(view.saved.photos.many ? "jobs.sell.imp.photo" : "jobs.sell.done.photos")}{" "}
                      <Link href={`${base}${view.saved.photos.path}`} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">
                        {t("jobs.sell.done.add")}
                      </Link>
                    </p>
                  ) : null}
                  {view.saved.noCount ? <p className="m-0">{t("jobs.sell.done.count")}</p> : null}
                </div>
              ) : null}
              <div className="rounded-xl border border-brand-edge bg-surface p-2 focus-within:shadow-[0_0_0_3px_color-mix(in_srgb,var(--v2-brand)_25%,transparent)]">
                <textarea ref={boxRef} id="sell-say" name="sell-say" rows={3} maxLength={600} value={text} onChange={(e) => setText(e.target.value)} placeholder={eg.say} data-voice="allow" autoFocus className="block w-full resize-none rounded-xl border-0 bg-transparent px-2 py-1.5 text-[16px] leading-snug text-ink outline-none placeholder:text-muted" />
                <div className="flex items-center justify-end gap-2">
                  <VoiceMic target={boxRef} size="icon" />
                  <button type="submit" aria-label={t("jobs.sell.say.go")} disabled={busy || (ownLists && target === "")} className="jb-press grid size-11 shrink-0 place-items-center rounded-md border border-brand-edge bg-brand text-on-brand disabled:opacity-60">
                    <ArrowRight aria-hidden="true" className="size-5" />
                  </button>
                </div>
              </div>
              <p className="m-0 text-[13.5px] leading-snug text-muted">{t("jobs.sell.u.note")}</p>
            </form>
          ) : null}

          {view.v === "form" ? (
            <form
              data-part="form"
              onSubmit={(e) => {
                e.preventDefault();
                void saveForm();
              }}
              className="flex flex-col gap-4"
            >
              {view.hint ? <p className="m-0 rounded-xl bg-[var(--jb-info-soft)] px-3.5 py-3 text-[14px] leading-snug text-ink">{view.hint}</p> : null}
              {view.said ? (
                <p data-part="form-said" className="m-0 text-[15px] leading-snug text-muted">
                  {t("jobs.sell.u.after")}: <q className="text-ink">{view.said}</q>
                </p>
              ) : null}
              {view.left ? <p role="status" data-part="left-out" className="m-0 text-[15px] font-semibold leading-snug text-amber-text">{t("jobs.sell.say.left", { words: view.left })}</p> : null}
              {view.said && knownOf((view.form as { name: string }).name) ? <p role="status" data-part="known" className="m-0 text-[15px] font-semibold leading-snug text-amber-text">{t("jobs.sell.imp.known_form")}</p> : null}
              {view.heard ? (
                <HeardPrice
                  amount={heardPrice(style, view.heard)}
                  busy={busy}
                  t={t}
                  onYes={() => {
                    const form = withPriceOf(style, view.form, view.heard ?? view.form);
                    setView({ ...view, form, heard: null });
                    const built = buildEntry(style, view.fresh ?? "draft", form, view.prior, ownerPrice, item);
                    setBad(built.ok ? null : built);
                    focusNext();
                  }}
                  onChange={() => {
                    setView({ ...view, heard: null });
                    dialogRef.current?.querySelector<HTMLInputElement>('[data-part="form"] input[inputmode]')?.focus();
                  }}
                />
              ) : null}
              <PutBack words={view.heard ? null : takenFromName(view.form.name, view.fullName, heardPrice(style, view.form) === view.fullPrice)} busy={busy} t={t} onPut={() => {
                  setView({ ...view, form: { ...view.form, name: view.fullName ?? view.form.name }, fullName: null });
                  focusNext();
                }} />
              <Fields item={item} eg={eg} style={style} form={view.form} set={(f) => {
                  setView({ ...view, form: f, heard: view.heard && heardPrice(style, f) === "" ? followRates(style, view.form, f, view.heard) : null });
                }} t={t} bad={bad} owner={ownerPrice} />
              <MoreFields style={style} form={view.form} set={(f) => setView({ ...view, form: f })} t={t} base={base} entry={view.prior} live={live} />
              <button type="submit" disabled={busy || Boolean(view.heard)} className={btnMain}>
                {busy ? t("jobs.sell.saving") : t(`jobs.sell.style.${style}.save`)}
              </button>
              {view.id && view.prior && style !== "products" ? (
                <button type="button" data-action="remove" disabled={busy} onClick={() => void remove()} className={btnQuiet}>
                  <Trash2 aria-hidden="true" className="mr-2 size-4" />
                  {removing ? t("jobs.sell.remove.sure") : t("jobs.sell.remove")}
                </button>
              ) : null}
            </form>
          ) : null}

          {view.v === "pick" ? (
            <div data-part="pick" className="flex flex-col gap-3">
              {chooser}
              <p className="m-0 text-[15px] leading-snug text-ink">{importing ? t("jobs.sell.imp.pick") : t(`jobs.sell.pick.${view.from}`)}</p>
              <label className={`${btnMain} cursor-pointer ${busy || (importing && target === "") ? "pointer-events-none opacity-60" : ""}`}>
                <Upload aria-hidden="true" className="size-4" />
                {busy ? t("jobs.sell.pick.reading") : importing ? t("jobs.sell.imp.pick.go") : t(`jobs.sell.pick.${view.from}.go`)}
                <input type="file" data-part="pick-file" accept={importing ? ".csv,.tsv,.txt,.xlsx,.xls,.pdf,image/*,.heic,.heif" : view.from === "photos" ? "image/*,.pdf,.heic,.heif" : ".csv,.tsv,.xls,.xlsx,.pdf"} disabled={busy || (importing && target === "")} onChange={(e) => void pick(e.target.files?.[0], (view as Extract<View, { v: "pick" }>).from)} className="sr-only" />
              </label>
              <p className="m-0 text-[13.5px] leading-snug text-muted">{t("jobs.sell.u.note")}</p>
              {view.from === "sheet" && priceListHref ? (
                <p className="m-0 text-[14px] leading-snug" data-part="pricelist-import">
                  {t("jobs.sell.pricelist.q")}{" "}
                  <Link href={priceListHref} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">
                    {t("jobs.sell.pricelist.go")}
                  </Link>
                </p>
              ) : null}
            </div>
          ) : null}

          {view.v === "import" && view.saved > 0 && view.rows.filter((r) => r.status === "ok").length === 0 && !busy ? (
            <div data-part="import-done" className="flex flex-col gap-3">
              <JobChip tone="done">{t("jobs.sell.done.chip")}</JobChip>
              <p className="m-0 text-[16px] font-semibold leading-snug text-ink">{view.list ? t("jobs.sell.imp.done_list", { n: view.saved, name: view.list.name }) : t("jobs.sell.imp.done", { n: view.saved })}</p>
              {view.list ? null : <p className="m-0 text-[15px] leading-snug text-muted">{t("jobs.sell.imp.photo")}</p>}
              {view.kept?.noCount ? <p className="m-0 text-[14px] text-muted">{t("jobs.sell.done.count")}</p> : null}
              {view.rows.some((r) => r.status !== "duplicate" && r.status !== "exists") ? <p className="m-0 text-[14px] text-muted">{t("jobs.sell.imp.left", { n: view.rows.filter((r) => r.status !== "duplicate" && r.status !== "exists").length })}</p> : null}
              {again ? <p role="status" data-part="left-out" className="m-0 text-[15px] font-semibold leading-snug text-amber-text">{t("jobs.sell.say.left", { words: view.left ?? again })}</p> : null}
              <div className="flex flex-wrap gap-2.5">
                <Link href={view.list ? `${base}/what-you-sell/lists/${view.list.id}` : `${base}/catalogue`} prefetch={false} className={`${btnMain} no-underline`}>
                  {view.list ? t("jobs.sell.imp.open_list", { name: view.list.name }) : t("jobs.sell.imp.photos_go")}
                </Link>
                <button type="button" onClick={() => finish(view.kept)} className={btnQuiet}>
                  {t("jobs.sell.done.later")}
                </button>
              </div>
            </div>
          ) : view.v === "import" ? (
            <>
              {/* (each row has an id of its own: the words that come back into the box are other products, never the ones just saved) */}
              {view.left ? <p role="status" data-part="left-out" className="m-0 text-[15px] font-semibold leading-snug text-amber-text">{t("jobs.sell.say.left", { words: view.left })}</p> : null}
              {!view.list && !ownerPrice ? <p data-part="admin-price" className="m-0 text-[14px] leading-snug text-muted">{t("jobs.sell.p.admin")}</p> : null}
            <ImportTable item={item} said={view.said} listName={view.list?.name} fillCategory={view.list?.categoryKey ? { label: t("jobs.sell.imp.cat_fill"), none: t("jobs.sell.imp.cat_none"), choices: view.list.choices, value: view.list.fill, onChange: (v: string) => setView((cur) => (cur.v === "import" && cur.list ? { ...cur, list: { ...cur.list, fill: v } } : cur)) } : undefined} rows={view.rows} added={new Set(view.added ?? [])} file={view.file} cut={view.cut} reading={view.reading ?? null} unreadable={view.unreadable === true} t={t} busy={busy} progress={progress} onRows={(rows) => setView((v) => (v.v === "import" ? { ...v, rows: withKnown(rows, new Set(v.added ?? [])) } : v))} onAdd={() => void (view.list ? addToList(view) : addImported(view.rows, view.added ?? []))} onCancel={onClose} />
            </>
          ) : null}

          {view.v === "understood" ? (
            <div data-part="understood" className="flex flex-col gap-3">
              {view.text ? (
                <div className="flex flex-col gap-1">
                  <span className="text-[13px] font-bold uppercase tracking-wide text-muted">{t("jobs.sell.u.after")}</span>
                  <q className="text-[15px] leading-snug text-ink">{view.text}</q>
                </div>
              ) : null}
              {view.left ? <p role="status" data-part="left-out" className="m-0 text-[15px] font-semibold leading-snug text-amber-text">{t("jobs.sell.say.left", { words: view.left })}</p> : null}
              <ul className="m-0 flex list-none flex-col divide-y divide-line overflow-hidden rounded-xl border border-line bg-surface p-0">
                {view.entries.map((e, i) => (
                  <li key={e.id} className="flex min-h-14 flex-wrap items-center gap-3 px-4 py-2.5">
                    <SellRowBody entry={e} t={t} whole />
                    {e.style === "products" && e.keep.fabric !== "other" ? <span data-part="fabric-said" className="text-[14px] text-muted">{t(`catalogue.fabric.${e.keep.fabric}`)}</span> : null}
                    {reasonOf(e) ? <p data-part="price-problem" className="order-last m-0 basis-full text-[14px] font-semibold leading-snug text-red-text">{reasonOf(e)}</p> : null}
                    {unitReason(e) ? <p data-part="unit-problem" className="order-last m-0 basis-full text-[14px] font-semibold leading-snug text-amber-text">{unitReason(e)}</p> : null}
                    {there(e) ? (
                      <div data-part="known" className="order-last flex basis-full flex-wrap items-center gap-2 text-[14px] font-semibold leading-snug text-amber-text">
                        {t("jobs.sell.imp.s.exists")}
                        <button type="button" data-action="add-second" disabled={busy} onClick={() => setView({ ...view, second: [...(view.second ?? []), e.id] })} className="jb-press min-h-11 rounded-md border border-edge bg-surface px-3.5 text-[14px] font-semibold text-ink">
                          {t("jobs.sell.imp.second")}
                        </button>
                      </div>
                    ) : null}
                    {asks(e) && !asksAll ? (
                      <div className="order-last basis-full pb-1">
                        <HeardPrice amount={heardPrice(style, formOf(e))} busy={busy} t={t} onYes={() => {
                            setView({ ...view, yes: [...(view.yes ?? []), e.id] });
                            focusNext();
                          }} onChange={() => changeOne(e)} />
                      </div>
                    ) : null}
                    {view.entries.length > 1 && (!asks(e) || asksAll) ? (
                      <button type="button" data-action="change-one" aria-label={`${t("jobs.sell.u.change")}: ${i + 1}`} onClick={() => changeOne(e)} className="jb-press min-h-11 shrink-0 rounded-md border border-edge bg-surface px-3.5 text-[14px] font-semibold text-ink">
                        {t("jobs.sell.u.change")}
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
              {unitWords.map((word) => {
                const rows = view.entries.filter((e): e is PriceEntry => saidUnit(e, word));
                const label = word === "" ? t("jobs.sell.u.unit_all") : t("jobs.sell.u.unit_word", { word: rows[0].unitSaid ?? word });
                return (
                  <Fld key={word} label={label}>
                    <Pick value={rows.every((e) => e.unit === rows[0].unit) ? (rows[0].unit ?? "") : ""} onChange={(v) => setView({ ...view, entries: view.entries.map((e) => (saidUnit(e, word) ? { ...e, unit: v === "" ? null : v } : e)) })} options={[{ id: "" as QtyUnit | "", text: t("jobs.sell.unit.pick") }, ...QTY_UNITS.map((id) => ({ id, text: t(`jobs.sell.unit.${id}`) }))]} label={label} />
                  </Fld>
                );
              })}
              {asksAll ? (
                <HeardPrice amount={null} count={view.entries.filter(asks).reduce((n, e) => n + (e.style === "pricelist" ? e.rates.length : 1), 0)} busy={busy} t={t} onYes={() => {
                    setView({ ...view, yes: [...(view.yes ?? []), ...view.entries.filter(asks).map((e) => e.id)] });
                    focusNext();
                  }} />
              ) : null}
              {view.notes.length > 0 ? (
                <ul data-part="notes" className="m-0 flex list-none flex-col gap-1.5 rounded-xl bg-[var(--jb-info-soft)] px-3.5 py-3 text-[14px] leading-snug text-ink">
                  {view.notes.map((n, i) => (
                    <li key={i} data-note={n.code}>
                      {n.row !== null ? `${t("jobs.sell.note.row", { n: n.row })} ` : ""}
                      {t(`jobs.sell.note.${n.code}`)}
                    </li>
                  ))}
                </ul>
              ) : null}
              <p className="m-0 text-[13.5px] leading-snug text-muted">{t("jobs.sell.u.note")}</p>
              <div className="flex flex-wrap gap-2.5">
                <button type="button" data-action="save-all" disabled={busy || view.entries.some(asks) || view.entries.some(there)} onClick={() => void saveAll((view as Extract<View, { v: "understood" }>).entries, (view as Extract<View, { v: "understood" }>).notes)} className={btnMain}>
                  <Check aria-hidden="true" className="size-4" />
                  {view.entries.length > 1 ? t("jobs.sell.u.save_all") : t("jobs.sell.u.save")}
                </button>
                {view.entries.length === 1 && !asks(view.entries[0]) ? (
                  <button type="button" data-action="change" onClick={() => changeOne(view.entries[0])} className={btnQuiet}>
                    {t("jobs.sell.u.change")}
                  </button>
                ) : view.entries.length === 1 ? null : (
                  <button type="button" onClick={onClose} className={btnQuiet}>
                    {t("jobs.sell.u.not_now")}
                  </button>
                )}
              </div>
            </div>
          ) : null}

          {view.v === "done" ? (
            <div data-part="done" className="flex flex-col gap-3">
              <JobChip tone="done">{t("jobs.sell.done.chip")}</JobChip>
              {view.photosPath ? <p className="m-0 text-[15px] leading-snug text-ink">{t("jobs.sell.done.photos")}</p> : null}
              {view.note ? <p className="m-0 text-[14px] text-muted">{t("jobs.sell.done.count")}</p> : null}
              <div className="flex flex-wrap gap-2.5">
                {view.photosPath ? (
                  <Link href={`${base}${view.photosPath}`} prefetch={false} className={`${btnMain} no-underline`}>
                    {t("jobs.sell.done.add")}
                  </Link>
                ) : null}
                <button type="button" onClick={onClose} className={btnQuiet}>
                  {t(view.photosPath ? "jobs.sell.done.later" : "jobs.sell.close")}
                </button>
              </div>
            </div>
          ) : null}

          {view.v === "uploaded" ? (
            <div data-part="uploaded" className="flex flex-col gap-3">
              <div className="flex min-h-14 items-center gap-3 rounded-xl border border-line px-4 py-2.5">
                <SellRowBody entry={view.entry} t={t} />
              </div>
              <p className="m-0 text-[15px] leading-snug text-ink">{t("jobs.sell.uploaded")}</p>
              <Link href={`${base}/price-list`} prefetch={false} data-part="open-price-list" className={`${btnMain} no-underline`}>
                {t("jobs.sell.uploaded.go")}
              </Link>
            </div>
          ) : null}

          {view.v === "message" && view.text !== "" ? (
            <div data-part="message" className="flex flex-col gap-3">
              <p className="m-0 text-[15px] leading-snug text-ink">{view.text}</p>
              <button type="button" onClick={onClose} className={btnQuiet}>
                {t("jobs.sell.close")}
              </button>
            </div>
          ) : null}
          {view.v === "message" && view.text === "" ? <div aria-hidden="true" className="jb-skeleton h-24 w-full" /> : null}

          {error ? (
            <p role="alert" data-part="error" className="m-0 text-[14px] font-semibold text-red-text">
              {error}
            </p>
          ) : null}
          {mfa ? (
            <Link href="/app/security" prefetch={false} data-part="security" className={`${btnQuiet} self-start no-underline`}>
              {t("jobs.tb.s5.security")}
            </Link>
          ) : null}
        </div>
      </div>
    </div>
  );
}
