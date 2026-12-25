"use client";

import { COLOUR_DOT, MultiPick } from "./MultiPick";

import { COLOURS, FABRICS, MAX_BORDER, MAX_COLOURS, MAX_NAME, MAX_OCCASIONS, OCCASIONS, PRICE_BANDS, STOCK_STATUSES, ZARIS, type Colour, type Fabric, type Item, type Occasion, type PriceBand, type StockStatus, type Zari } from "@/lib/api/catalogue";
import type { FormField } from "@/lib/packs/form-fields";

import { CustomFieldsInputs, type FieldValues } from "../fields/CustomFieldsInputs";
import { Tick } from "../ds/Tick";
import { EffectLine, MoreBox, pgCard } from "../jobs/pages/parts";
import { Choose, Sentence } from "../jobs/rules/parts";
import { say, type TodayWords } from "../today/today-words";
import { field, help, label } from "../visits/styles";
import { vocab } from "./ItemCard";
import { bandText } from "./catalogue-logic";

/** What the form of the saree holds (it lives in the editor; this part only draws it and says every change). */
export type ItemFormValues = {
  words: TodayWords;
  busy: boolean;
  owner: boolean;
  item: Item | null;
  name: string;
  /** "" = not chosen yet (a new saree) */
  fabric: Fabric | "";
  colours: readonly Colour[];
  zari: Zari;
  border: string;
  occasions: readonly Occasion[];
  band: PriceBand | "";
  stock: StockStatus;
  fields?: readonly FormField[];
  custom: FieldValues;
  priceText: string;
  clearPrice: boolean;
  /** the saree will be shown to customers when it is saved */
  shown: boolean;
};
export type ItemFormSetters = {
  setName: (v: string) => void;
  setFabric: (v: Fabric) => void;
  setColours: (f: (cur: Colour[]) => Colour[]) => void;
  setZari: (v: Zari) => void;
  setBorder: (v: string) => void;
  setOccasions: (f: (cur: Occasion[]) => Occasion[]) => void;
  setBand: (v: PriceBand | "") => void;
  setStock: (v: StockStatus) => void;
  setCustom: (v: FieldValues) => void;
  setPriceText: (v: string) => void;
  setClearPrice: (v: boolean) => void;
};

/**
 * The add or change form of a saree under JOBS (the simplicity pass): the name, then the fabric and the price range (it may stay empty), ONE sentence with both once they are chosen ("A Kanchi pattu saree, about ₹10,000 to ₹25,000.") and the colours, with one live line that says what customers will see.
 * The zari, the border, the occasions, how many are in stock, the exact price (the Owner's, with its own help line) and the business type's extra fields are under "More choices" on the same page. Every field of before is here, with the same limits
 * (a name up to 120 letters, 1 to 4 colours, up to 4 occasions, a border up to 120 letters) and the same values; the editor still does the saving, in the same order, with the same refusals.
 */
export function ItemFieldsSimple(p: ItemFormValues & ItemFormSetters) {
  const { words, busy } = p;
  const t = (k: string, v?: Record<string, string | number>) => say(words, k, v);
  const fabricName = (f: string) => (f === "" ? t("catalogue.err.fabric") : vocab(words, "fabric", f, f));
  const pickWords = { choose: t("catalogue.pick.choose"), done: t("catalogue.pick.done"), remove: (name: string) => t("catalogue.pick.remove", { name }), none: t("catalogue.pick.none"), count: (n: number, max: number) => t("catalogue.pick.count", { n, max }) };
  const nameShown = p.name.trim() || t("jobs.pg.item.noname");
  return (
    <div className="flex flex-col gap-4" data-part="item-fields" data-simple="">
      <section className={`${pgCard} flex flex-col gap-3`} aria-label={t("jobs.pg.item.card")}>
        <div>
          <label htmlFor="cat-name" className={label}>
            {t("catalogue.field.name")}
          </label>
          <input id="cat-name" value={p.name} maxLength={MAX_NAME} disabled={busy} onChange={(e) => p.setName(e.target.value)} aria-describedby="cat-name-help" className={`${field} write-ctl`} />
          <p id="cat-name-help" className={help}>
            {t("catalogue.form.name.help")}
          </p>
        </div>
        <div className="grid grid-cols-1 gap-4 min-[480px]:grid-cols-2">
          <div>
            <label htmlFor="cat-fabric" className={label}>
              {t("catalogue.field.fabric")}
            </label>
            <select id="cat-fabric" value={p.fabric} disabled={busy} onChange={(e) => p.setFabric(e.target.value as Fabric)} className={field}>
              {p.fabric === "" ? (
                <option value="" disabled>
                  {t("catalogue.err.fabric")}
                </option>
              ) : null}
              {FABRICS.map((f) => (
                <option key={f} value={f}>
                  {fabricName(f)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="cat-band" className={label}>
              {t("catalogue.field.price_band")}
            </label>
            <select id="cat-band" value={p.band} disabled={busy} onChange={(e) => p.setBand(e.target.value as PriceBand | "")} className={field}>
              {(["", ...PRICE_BANDS] as const).map((b) => (
                <option key={b} value={b}>
                  {bandText(words, b)}
                </option>
              ))}
            </select>
          </div>
        </div>
        {/* the sentence only once both are chosen: with a gap in it, it reads as nonsense ("A Choose the fabric saree") */}
        {p.fabric !== "" && p.band !== "" ? <Sentence line="item" template={t("jobs.pg.item.line")} parts={{ fabric: () => <b>{fabricName(p.fabric)}</b>, band: () => <b>{bandText(words, p.band)}</b> }} /> : null}
        {/* one compact field instead of 17 tick boxes (owner, 25 Dec 2026): the picked colours as small tags, the list opens below with a colour dot beside each name */}
        <MultiPick id="cat-colours" label={t("catalogue.field.colours")} help={t("catalogue.form.colours.help")} options={COLOURS} value={p.colours} max={MAX_COLOURS} text={(c) => vocab(words, "colour", c, c)} dot={(c) => COLOUR_DOT[c] ?? null} disabled={busy} onChange={(next) => p.setColours(() => next)} words={pickWords} />
        <EffectLine part="item-effect" label={t("jobs.pg.item.effect.label")} text={p.shown && p.fabric === "" ? t("catalogue.err.fabric") : p.shown && p.band === "" ? t("jobs.pg.item.effect.no_price", { name: nameShown, fabric: fabricName(p.fabric) }) : p.shown ? t("jobs.pg.item.effect.shown", { name: nameShown, fabric: fabricName(p.fabric), band: bandText(words, p.band) }) : t("jobs.pg.item.effect.hidden", { name: nameShown })} />
      </section>
      <MoreBox title={t("jobs.pg.more")} sub={t("jobs.pg.item.more.sub")}>
        <Sentence line="zari" template={t("jobs.pg.item.zari")} parts={{ zari: () => <Choose aria={t("catalogue.field.zari")} value={p.zari} options={ZARIS} text={(z) => t(`catalogue.zari.${z}`)} disabled={busy} onChange={(v) => p.setZari(v as Zari)} /> }} />
        <Sentence line="stock" template={t("jobs.pg.item.stock")} parts={{ stock: () => <Choose aria={t("catalogue.field.stock")} value={p.stock} options={STOCK_STATUSES} text={(s) => t(`catalogue.stock.${s}`)} disabled={busy} onChange={(v) => p.setStock(v as StockStatus)} /> }} />
        <div>
          <label htmlFor="cat-border" className={label}>
            {t("catalogue.field.border")}
          </label>
          <input id="cat-border" value={p.border} maxLength={MAX_BORDER} disabled={busy} onChange={(e) => p.setBorder(e.target.value)} aria-describedby="cat-border-help" className={`${field} write-ctl`} />
          <p id="cat-border-help" className={help}>
            {t("catalogue.form.border.help")}
          </p>
        </div>
        <MultiPick id="cat-occasions" label={t("catalogue.field.occasions")} help={t("catalogue.form.occasions.help")} options={OCCASIONS} value={p.occasions} max={MAX_OCCASIONS} text={(o) => vocab(words, "occasion", o, o)} disabled={busy} onChange={(next) => p.setOccasions(() => next)} words={pickWords} />
        {p.fields && p.fields.length > 0 ? <CustomFieldsInputs fields={p.fields} values={p.custom} onChange={p.setCustom} words={{ title: t("fields.form.title"), yes: t("fields.form.yes"), no: t("fields.form.no"), pick: t("fields.form.pick") }} idPrefix="cat-cf" disabled={busy} /> : null}
        <div data-part="exact-price" className="rounded-xl border border-line p-3.5">
          {p.owner ? (
            <>
              <label htmlFor="cat-price" className={label}>
                {t("catalogue.field.price")} (₹)
              </label>
              <input id="cat-price" inputMode="decimal" autoComplete="off" value={p.priceText} disabled={busy || p.clearPrice} onChange={(e) => p.setPriceText(e.target.value)} aria-describedby="cat-price-help" className={`${field} write-ctl max-w-60`} />
              <p id="cat-price-help" className={help}>
                {t("catalogue.form.price.owner")}
              </p>
              {p.item?.price_text ? (
                <div className="mt-2 flex flex-col gap-1">
                  <p className="m-0 text-base font-semibold">{t("catalogue.form.price.now", { price: p.item.price_text })}</p>
                  <Tick label={t("catalogue.form.price.clear")} checked={p.clearPrice} disabled={busy} onChange={(e) => p.setClearPrice(e.target.checked)} />
                </div>
              ) : null}
            </>
          ) : (
            <>
              <p className="m-0 text-sm font-semibold">{t("catalogue.field.price")}</p>
              <p className="m-0 mt-1 text-base">{p.item?.price_text ?? t("catalogue.field.none")}</p>
              <p className={help}>{t("catalogue.form.price.other")}</p>
            </>
          )}
        </div>
      </MoreBox>
    </div>
  );
}
