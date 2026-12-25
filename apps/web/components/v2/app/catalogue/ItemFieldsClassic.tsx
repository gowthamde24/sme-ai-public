"use client";

import { COLOUR_DOT, MultiPick } from "./MultiPick";
import { COLOURS, FABRICS, MAX_BORDER, MAX_COLOURS, MAX_NAME, MAX_OCCASIONS, OCCASIONS, PRICE_BANDS, STOCK_STATUSES, ZARIS, type Fabric, type PriceBand, type StockStatus, type Zari } from "@/lib/api/catalogue";

import { CustomFieldsInputs } from "../fields/CustomFieldsInputs";
import { say } from "../today/today-words";
import { field, help, label } from "../visits/styles";
import { vocab } from "./ItemCard";
import type { ItemFormSetters, ItemFormValues } from "./ItemFieldsSimple";
import { bandText } from "./catalogue-logic";

const checkBox = "size-5 shrink-0 accent-brand-text";

/** The fields of the add or change form of a saree without JOBS: every field in the open, one under the other. The editor holds the values and does the saving. */
export function ItemFieldsClassic(p: ItemFormValues & ItemFormSetters) {
  const { words, busy, owner, item, name, fabric, colours, zari, border, occasions, band, stock, custom, priceText, clearPrice } = p;
  const pickWords = { choose: say(words, "catalogue.pick.choose"), done: say(words, "catalogue.pick.done"), remove: (name: string) => say(words, "catalogue.pick.remove", { name }), none: say(words, "catalogue.pick.none"), count: (n: number, max: number) => say(words, "catalogue.pick.count", { n, max }) };
  return (
    <>
      <div>
        <label htmlFor="cat-name" className={label}>
          {say(words, "catalogue.field.name")}
        </label>
        <input id="cat-name" value={name} maxLength={MAX_NAME} disabled={busy} onChange={(e) => p.setName(e.target.value)} aria-describedby="cat-name-help" className={field} />
        <p id="cat-name-help" className={help}>
          {say(words, "catalogue.form.name.help")}
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 min-[480px]:grid-cols-2">
        <div>
          <label htmlFor="cat-fabric" className={label}>
            {say(words, "catalogue.field.fabric")}
          </label>
          <select id="cat-fabric" value={fabric} disabled={busy} onChange={(e) => p.setFabric(e.target.value as Fabric)} className={field}>
            {fabric === "" ? (
              <option value="" disabled>
                {say(words, "catalogue.err.fabric")}
              </option>
            ) : null}
            {FABRICS.map((f) => (
              <option key={f} value={f}>
                {vocab(words, "fabric", f, f)}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="cat-zari" className={label}>
            {say(words, "catalogue.field.zari")}
          </label>
          <select id="cat-zari" value={zari} disabled={busy} onChange={(e) => p.setZari(e.target.value as Zari)} className={field}>
            {ZARIS.map((z) => (
              <option key={z} value={z}>
                {say(words, `catalogue.zari.${z}`)}
              </option>
            ))}
          </select>
        </div>
      </div>

      <MultiPick id="cat-colours" label={say(words, "catalogue.field.colours")} help={say(words, "catalogue.form.colours.help")} options={COLOURS} value={colours} max={MAX_COLOURS} text={(c) => vocab(words, "colour", c, c)} dot={(c) => COLOUR_DOT[c] ?? null} disabled={busy} onChange={(next) => p.setColours(() => next)} words={pickWords} />

      <div>
        <label htmlFor="cat-border" className={label}>
          {say(words, "catalogue.field.border")}
        </label>
        <input id="cat-border" value={border} maxLength={MAX_BORDER} disabled={busy} onChange={(e) => p.setBorder(e.target.value)} aria-describedby="cat-border-help" className={field} />
        <p id="cat-border-help" className={help}>
          {say(words, "catalogue.form.border.help")}
        </p>
      </div>

      <MultiPick id="cat-occasions" label={say(words, "catalogue.field.occasions")} help={say(words, "catalogue.form.occasions.help")} options={OCCASIONS} value={occasions} max={MAX_OCCASIONS} text={(o) => vocab(words, "occasion", o, o)} disabled={busy} onChange={(next) => p.setOccasions(() => next)} words={pickWords} />

      <div className="grid grid-cols-1 gap-4 min-[480px]:grid-cols-2">
        <div>
          <label htmlFor="cat-band" className={label}>
            {say(words, "catalogue.field.price_band")}
          </label>
          <select id="cat-band" value={band} disabled={busy} onChange={(e) => p.setBand(e.target.value as PriceBand | "")} aria-describedby="cat-band-help" className={field}>
            <option value="">{bandText(words, "")}</option>
            {PRICE_BANDS.map((b) => (
              <option key={b} value={b}>
                {bandText(words, b)}
              </option>
            ))}
          </select>
          <p id="cat-band-help" className={help}>
            {say(words, "catalogue.form.band.help")}
          </p>
        </div>
        <div>
          <label htmlFor="cat-stock" className={label}>
            {say(words, "catalogue.field.stock")}
          </label>
          <select id="cat-stock" value={stock} disabled={busy} onChange={(e) => p.setStock(e.target.value as StockStatus)} className={field}>
            {STOCK_STATUSES.map((s) => (
              <option key={s} value={s}>
                {say(words, `catalogue.stock.${s}`)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {p.fields && p.fields.length > 0 ? <CustomFieldsInputs fields={p.fields} values={custom} onChange={p.setCustom} words={{ title: say(words, "fields.form.title"), yes: say(words, "fields.form.yes"), no: say(words, "fields.form.no"), pick: say(words, "fields.form.pick") }} idPrefix="cat-cf" disabled={busy} /> : null}

      <div data-part="exact-price" className="rounded-xl border border-line p-4">
        {owner ? (
          <>
            <label htmlFor="cat-price" className={label}>
              {say(words, "catalogue.field.price")} (₹)
            </label>
            <input id="cat-price" inputMode="decimal" autoComplete="off" value={priceText} disabled={busy || clearPrice} onChange={(e) => p.setPriceText(e.target.value)} aria-describedby="cat-price-help" className={`${field} max-w-60`} />
            <p id="cat-price-help" className={help}>
              {say(words, "catalogue.form.price.owner")}
            </p>
            {item?.price_text ? (
              <div className="mt-2 flex flex-col gap-1">
                <p className="text-base font-semibold">{say(words, "catalogue.form.price.now", { price: item.price_text })}</p>
                <label className="flex min-h-11 items-center gap-3 text-base">
                  <input type="checkbox" className={checkBox} checked={clearPrice} disabled={busy} onChange={(e) => p.setClearPrice(e.target.checked)} />
                  {say(words, "catalogue.form.price.clear")}
                </label>
              </div>
            ) : null}
          </>
        ) : (
          <>
            <p className="text-sm font-semibold">{say(words, "catalogue.field.price")}</p>
            <p className="mt-1 text-base">{item?.price_text ?? say(words, "catalogue.field.none")}</p>
            <p className={help}>{say(words, "catalogue.form.price.other")}</p>
          </>
        )}
      </div>
    </>
  );
}
