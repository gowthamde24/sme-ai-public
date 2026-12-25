"use client";

import { COLOURS, MAX_ABOUT, MAX_COLOURS, MAX_NAME, PRICE_BANDS, STOCK_STATUSES, type Colour, type Item, type PriceBand, type StockStatus } from "@/lib/api/catalogue";
import type { FormField } from "@/lib/packs/form-fields";

import { CustomFieldsInputs, type FieldValues } from "../fields/CustomFieldsInputs";
import { Tick } from "../ds/Tick";
import { MoreBox, pgCard } from "../jobs/pages/parts";
import { say, type TodayWords } from "../today/today-words";
import { field, help, label } from "../visits/styles";
import { vocab } from "./ItemCard";
import { bandText } from "./catalogue-logic";

export type ProductFormProps = {
  words: TodayWords;
  busy: boolean;
  owner: boolean;
  item: Item | null;
  name: string;
  about: string;
  colours: readonly Colour[];
  band: PriceBand | "";
  stock: StockStatus;
  fields?: readonly FormField[];
  custom: FieldValues;
  priceText: string;
  clearPrice: boolean;
  setName: (v: string) => void;
  setAbout: (v: string) => void;
  setColours: (f: (cur: Colour[]) => Colour[]) => void;
  setBand: (v: PriceBand | "") => void;
  setStock: (v: StockStatus) => void;
  setCustom: (v: FieldValues) => void;
  setPriceText: (v: string) => void;
  setClearPrice: (v: boolean) => void;
};

/**
 * The add or change form of an item of any business that shows things (module `photo_items`, 25 Dec 2026): under the photos the name, the price (exact, the Owner's alone, or a range) and a short description; the stock, the colours and the
 * business type's extra fields are folded away. A name is enough to save. The words come in the business type's own (a dish, a vehicle, an item); nothing here is about sarees.
 */
export function ItemFieldsProduct(p: ProductFormProps) {
  const { words, busy } = p;
  const t = (k: string, v?: Record<string, string | number>) => say(words, k, v);
  const typed = p.priceText.trim() !== "";
  return (
    <div className="flex flex-col gap-4" data-part="item-fields" data-product="">
      <section className={`${pgCard} flex flex-col gap-4`} aria-label={t("jobs.pg.item.card")}>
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
          <div data-part="exact-price">
            {p.owner ? (
              <>
                <label htmlFor="cat-price" className={label}>
                  {t("catalogue.field.price")} (₹)
                </label>
                <input id="cat-price" inputMode="decimal" autoComplete="off" value={p.priceText} disabled={busy || p.clearPrice} onChange={(e) => p.setPriceText(e.target.value)} aria-describedby="cat-price-help" className={`${field} write-ctl`} />
                <p id="cat-price-help" className={help}>
                  {t("catalogue.form.price.item")}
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
          <div>
            <label htmlFor="cat-band" className={label}>
              {t("catalogue.field.price_band")}
            </label>
            {/* an exact price brings its own range: then there is nothing to choose */}
            <select id="cat-band" value={p.band} disabled={busy || typed} onChange={(e) => p.setBand(e.target.value as PriceBand | "")} className={field}>
              {(["", ...PRICE_BANDS] as const).map((b) => (
                <option key={b} value={b}>
                  {bandText(words, b)}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div>
          <label htmlFor="cat-about" className={label}>
            {t("catalogue.field.about")}
          </label>
          <textarea id="cat-about" rows={3} value={p.about} maxLength={MAX_ABOUT} disabled={busy} onChange={(e) => p.setAbout(e.target.value)} aria-describedby="cat-about-help" className={`${field} write-ctl min-h-24 py-2.5`} />
          <p id="cat-about-help" className={help}>
            {t("catalogue.form.about.help")}
          </p>
        </div>
      </section>
      <MoreBox title={t("jobs.pg.more")} sub={t("catalogue.form.more.item")}>
        <div>
          <label htmlFor="cat-stock" className={label}>
            {t("catalogue.field.stock")}
          </label>
          <select id="cat-stock" value={p.stock} disabled={busy} onChange={(e) => p.setStock(e.target.value as StockStatus)} className={field}>
            {STOCK_STATUSES.map((s) => (
              <option key={s} value={s}>
                {t(`catalogue.stock.${s}`)}
              </option>
            ))}
          </select>
        </div>
        <fieldset className="m-0 flex min-w-0 flex-col gap-1 border-0 p-0">
          <legend className="mb-1 text-sm font-semibold">{t("catalogue.field.colours")}</legend>
          <div className="flex flex-wrap gap-x-4">
            {COLOURS.map((c) => (
              <Tick key={c} label={vocab(words, "colour", c, c)} checked={p.colours.includes(c)} disabled={busy || (!p.colours.includes(c) && p.colours.length >= MAX_COLOURS)} onChange={(e) => p.setColours((cur) => (e.target.checked ? [...cur, c] : cur.filter((x) => x !== c)))} />
            ))}
          </div>
          <p className={help}>{t("catalogue.form.colours.item")}</p>
        </fieldset>
        {p.fields && p.fields.length > 0 ? <CustomFieldsInputs fields={p.fields} values={p.custom} onChange={p.setCustom} words={{ title: t("fields.form.title"), yes: t("fields.form.yes"), no: t("fields.form.no"), pick: t("fields.form.pick") }} idPrefix="cat-cf" disabled={busy} /> : null}
      </MoreBox>
    </div>
  );
}
