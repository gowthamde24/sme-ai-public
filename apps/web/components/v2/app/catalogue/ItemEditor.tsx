"use client";

import { guessFabric } from "@/lib/catalogue/fabric-guess";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { MAX_COLOURS, MAX_NAME, MAX_PHOTOS, PHOTO_TYPES, type Colour, type Fabric, type Item, type Occasion, type Photo, type PriceBand, type StockStatus, type Zari } from "@/lib/api/catalogue";

import type { FormField } from "@/lib/packs/form-fields";

import type { FieldValues } from "../fields/CustomFieldsInputs";
import { say, type TodayWords } from "../today/today-words";
import { errorLine, help, okLine, primary, quiet } from "../visits/styles";
import { Tick } from "../ds/Tick";
import { CategoryField, type CategoryChoice } from "./CategoryField";
import { FreshPhotos } from "./FreshPhotos";
import { ItemFieldsClassic } from "./LazyItemFieldsClassic";
import { ItemFieldsProduct } from "./LazyItemFieldsProduct";
import { ItemFieldsSimple } from "./LazyItemFieldsSimple";
import { PhotoDrop } from "./PhotoDrop";
import { PhotoTray, type TraySlot } from "./PhotoTray";
import { bandForPaise, itemRupeesToPaise, moveItem, rupeesToPaise, soonestExpiry } from "./catalogue-logic";
import type { EditorActions, ItemOutcome, SaveInput, Uploader } from "./catalogue-types";
import { photoErrorKey } from "./photo-errors";
import type { preparePhoto } from "./prepare-photo";
import { quietButton } from "@/components/v2/quiet-button";

type Slot =
  | { key: string; kind: "saved"; photoId: string }
  | { key: string; kind: "new"; photoId: string; file: File; preview: string | null; status: "waiting" | "uploading" | "done" | "failed"; percent: number; error: string | null; stored: Photo | null };

export type ItemEditorProps = {
  /** Design system v6 (DESIGN_V6): the one main button says "Publish" when pressing it shows a saree that customers do not see yet, else "Save". */
  v6?: boolean;
  /** `/app/tenants/<id>` */
  base: string;
  /** The item's id: the page makes one for a new item (a second press of Save is a retry, never a second saree). */
  itemId: string;
  /** null = a new saree. */
  item: Item | null;
  role: "owner" | "admin";
  words: TodayWords;
  actions: EditorActions;
  /** the shop's own categories (C1, 998866) for the "Category" field; null/absent = the field is not drawn */
  categories?: readonly { id: string; name: string }[] | null;
  /** The upload route of this saree. */
  uploadUrl: string;
  /** For tests: stand-ins for the network and for the picture shrinker. */
  uploader?: Uploader;
  prepare?: typeof preparePhoto;
  go?: (href: string) => void;
  /** The extra fields of the business type for a catalogue item (job CL), in the person's language, and the values this item has now. */
  fields?: readonly FormField[];
  custom?: FieldValues;
  /** JOBS (the simplicity pass): the form is the name, one sentence with the choices inside it and the colours, and "More choices"; the saving is the same */
  simple?: boolean;
  /** The business type has `photo_items`: the short form in its own words (the photo first, name, price, description; the rest folded away) and the save without the saree's fields. */
  product?: boolean;
};

let slotSeq = 0;
/** A key for a row of the tray: only needs to differ from the others on this page. */
const newKey = () => `new-${++slotSeq}`;

/**
 * Add or change a saree (job BC; Owner and Admin). Everything the person chooses is kept in the form until Save; Save then does the work in a fixed order, and says which step it is on:
 *  1. the details (kept hidden if the saree is new or about to be shown, so a saree with no photo is never shown),
 *  2. the new photos, one at a time, each with its own progress bar (a photo that fails is marked and can be tried again; the others still go),
 *  3. the photos taken off, 4. the new order (the first is the cover), 5. "show to customers" last, once a photo is there.
 * The same ids are used on a second try, so nothing doubles. The exact price is the Owner's alone (and needs the second factor): an Admin's form has no price field and sends none, so it stays as it is.
 */
export function ItemEditor(p: ItemEditorProps) {
  const { words, item } = p;
  const router = useRouter();
  const go = p.go ?? ((href: string) => router.push(href));
  // the picture shrinker and the uploader are loaded when the first photo is picked, not with the page (a saree route's first-visit JavaScript has a budget)
  const upload = React.useMemo<Uploader>(
    () => p.uploader ?? ((file, photoId, onProgress) => import("./upload-client").then((m) => m.uploaderFor(p.uploadUrl)(file, photoId, onProgress)).catch(() => ({ ok: false as const, code: "network" as const }))),
    [p.uploader, p.uploadUrl],
  );
  const prepare: typeof preparePhoto = p.prepare ?? ((file) => import("./prepare-photo").then((m) => m.preparePhoto(file)).catch(() => ({ ok: false as const, code: "photo_type_unsupported" as const })));
  const owner = p.role === "owner";
  const [catChoice, setCatChoice] = React.useState<CategoryChoice | undefined>(undefined);
  const product = p.product === true;
  const paiseOf = product ? itemRupeesToPaise : rupeesToPaise;
  const [about, setAbout] = React.useState(item?.description ?? "");

  const [name, setNameRaw] = React.useState(item?.name ?? "");
  const setName = (v: string) => {
    setNameRaw(v);
    if (!product && !item && !chosen.fabric) setFabric(guessFabric(v) ?? "");
  };
  // a NEW saree starts with no fabric (Save asks for it) and no price range (it may stay empty: then the assistant says that the shop tells the price): both are told to customers, so neither is ever filled in for the owner
  const [fabric, setFabric] = React.useState<Fabric | "">(item?.fabric ?? "");
  const [colours, setColours] = React.useState<Colour[]>(item?.colours ?? []);
  const [zari, setZari] = React.useState<Zari>(item?.zari ?? "none");
  const [border, setBorder] = React.useState(item?.border ?? "");
  const [occasions, setOccasions] = React.useState<Occasion[]>(item?.occasions ?? []);
  const [band, setBand] = React.useState<PriceBand | "">(item?.price_band ?? "");
  const [ownBand, setOwnBand] = React.useState(band); // the range the owner chose (or the item has), without an exact price typed here
  const chooseBand = (v: PriceBand | "") => {
    setOwnBand(v);
    setBand(v);
  };
  const [stock, setStock] = React.useState<StockStatus>(item?.stock_status ?? "in_stock");
  const [active, setActive] = React.useState(item?.active ?? false);
  // a NEW saree: the fabric follows the name and "show to customers" turns on with the first photo, until the owner chooses herself (ten sarees in a row must not all end up as the first fabric of the list and hidden)
  const [chosen, setChosen] = React.useState({ fabric: false, shown: false });
  const [custom, setCustom] = React.useState<FieldValues>(p.custom ?? {});
  const [priceText, setPriceText] = React.useState("");
  // the range follows the exact price, so the two never contradict each other; taking the price away takes its range away too
  const typePrice = (v: string) => {
    setPriceText(v);
    const paise = paiseOf(v);
    setBand(paise !== null ? bandForPaise(paise) : ownBand);
  };
  const [clearPrice, setClearPrice] = React.useState(false);
  const [slots, setSlots] = React.useState<Slot[]>(() => (item?.photos ?? []).map((ph) => ({ key: ph.id, kind: "saved" as const, photoId: ph.id })));
  const [removed, setRemoved] = React.useState<string[]>([]);
  const [known, setKnown] = React.useState<Map<string, Photo>>(() => new Map((item?.photos ?? []).map((ph) => [ph.id, ph])));
  const [server, setServer] = React.useState<Item | null>(item);
  const [busy, setBusy] = React.useState(false);
  const [step, setStep] = React.useState<string | null>(null);
  const [problem, setProblem] = React.useState<{ text: string; mfa?: boolean } | null>(null);
  const [note, setNote] = React.useState<string | null>(null);
  const [picked, setPicked] = React.useState<string[]>([]);
  const takeRef = React.useRef<HTMLInputElement>(null);
  const chooseRef = React.useRef<HTMLInputElement>(null);
  const slotsRef = React.useRef(slots);
  React.useEffect(() => {
    slotsRef.current = slots;
  });

  // links from the server's latest read win over the ones held here (they are newer after the page refreshed itself)
  const fromServer = React.useMemo(() => new Map((item?.photos ?? []).map((ph) => [ph.id, ph])), [item]);
  const photoOf = (id: string): Photo | undefined => fromServer.get(id) ?? known.get(id);

  React.useEffect(() => {
    return () => {
      for (const s of slotsRef.current) if (s.kind === "new" && s.preview) URL.revokeObjectURL(s.preview);
    };
  }, []);

  const liveCount = slots.length;
  const showActive = active && liveCount > 0;
  const patch = (key: string, change: Partial<Extract<Slot, { kind: "new" }>>) => setSlots((cur) => cur.map((s) => (s.key === key && s.kind === "new" ? { ...s, ...change } : s)));

  async function addFiles(files: FileList | null) {
    if (!files || files.length === 0) return;
    const errors: string[] = [];
    const room = MAX_PHOTOS - slotsRef.current.length;
    const list = Array.from(files);
    const take = list.slice(0, Math.max(0, room));
    if (list.length > take.length) errors.push(say(words, "catalogue.photo.skipped", { n: list.length - take.length }));
    const added: Slot[] = [];
    for (const file of take) {
      if (!(PHOTO_TYPES as readonly string[]).includes(file.type)) {
        errors.push(`${file.name}: ${say(words, "catalogue.photo.err.type")}`);
        continue;
      }
      added.push({ key: newKey(), kind: "new", photoId: crypto.randomUUID(), file, preview: URL.createObjectURL(file), status: "waiting", percent: 0, error: null, stored: null });
    }
    setPicked(errors);
    if (added.length) {
      setSlots((cur) => [...cur, ...added]);
      if (!item && !chosen.shown) setActive(true);
    }
    if (takeRef.current) takeRef.current.value = "";
    if (chooseRef.current) chooseRef.current.value = "";
  }

  function removeAt(index: number) {
    const s = slots[index];
    if (!s) return;
    if (s.kind === "new") {
      if (s.preview) URL.revokeObjectURL(s.preview);
      // a photo that was already stored on the server (done) must be taken off there too
      if (s.stored) setRemoved((cur) => [...cur, s.stored!.id]);
    } else {
      setRemoved((cur) => [...cur, s.photoId]);
    }
    setSlots((cur) => cur.filter((_, i) => i !== index));
  }

  function whyOf(code: string): string {
    return say(words, photoErrorKey(code));
  }

  function refuse(out: Extract<ItemOutcome, { ok: false }>) {
    setProblem({ text: out.error, ...(out.mfa ? { mfa: true } : {}) });
    setStep(null);
    setBusy(false);
  }

  async function uploadOne(s: Extract<Slot, { kind: "new" }>): Promise<{ ok: true; photos: Photo[] } | { ok: false }> {
    const key = s.key;
    patch(key, { status: "uploading", percent: 0, error: null });
    const prepared = await prepare(s.file);
    if (!prepared.ok) {
      patch(key, { status: "failed", error: whyOf(prepared.code) });
      return { ok: false };
    }
    const out = await upload(prepared.blob, s.photoId, (percent) => patch(key, { percent }));
    if (!out.ok) {
      patch(key, { status: "failed", error: whyOf(out.code) });
      return { ok: false };
    }
    patch(key, { status: "done", percent: 100, stored: out.photo, error: null });
    setKnown((cur) => new Map([...cur, ...out.photos.map((ph) => [ph.id, ph] as const)]));
    return { ok: true, photos: out.photos };
  }

  async function save() {
    if (busy) return;
    setProblem(null);
    setNote(null);
    const trimmed = name.trim();
    if (trimmed.length < 1 || trimmed.length > MAX_NAME) return setProblem({ text: say(words, "catalogue.err.name") });
    if (!product && fabric === "") return setProblem({ text: say(words, "catalogue.err.fabric") });
    if (colours.length < (product ? 0 : 1) || colours.length > MAX_COLOURS) return setProblem({ text: say(words, "catalogue.err.colours") });
    let price: SaveInput["price"];
    if (owner && clearPrice) price = { clear: true };
    else if (owner && priceText.trim() !== "") {
      const paise = paiseOf(priceText);
      if (paise === null) return setProblem({ text: say(words, "catalogue.err.price") });
      price = { rupees: paise / 100 };
    }
    setBusy(true);
    const base: Omit<SaveInput, "active" | "price"> = { name: trimmed, ...(product ? { product: { description: about.trim() === "" ? null : about.trim() } } : {}), fabric: fabric === "" ? "other" : fabric, colours, zari, border: border.trim() === "" ? null : border.trim(), occasions, priceBand: band === "" ? null : band, stockStatus: stock };
    const wantShown = showActive;
    const shownNow = server?.active === true && wantShown; // keep it shown only if it already is; otherwise it is shown last, once a photo is there

    // the last photo goes and the "Show" tick was never taken off: the item can no longer be shown, but nobody hid it. To the API it looks like hiding (which makes the assistant forget the item), so it is told to keep what it had.
    const keepTell = active && liveCount === 0 && server?.active === true && server.assistant_may_tell !== undefined ? { assistantMayTell: server.assistant_may_tell } : {};
    setStep(say(words, "catalogue.save.details"));
    const first = await p.actions.save(p.itemId, { ...base, active: shownNow, ...keepTell, ...(price ? { price } : {}) });
    if (!first.ok) return refuse(first);
    let current: Item = first.item;
    // the extra fields of the business type go next; they do not stop the photos (a refusal is shown at the end)
    let customProblem: string | null = null;
    // the category goes after the details are saved (saving an item never touches it); a refusal is shown at the end and does not stop the photos
    if (catChoice !== undefined && p.actions.assignCategory) {
      const put = await p.actions.assignCategory(catChoice, p.itemId);
      if (!put.ok) customProblem = put.error;
      else setCatChoice(undefined);
    }
    if (p.fields && p.fields.length > 0 && p.actions.saveCustom) {
      const kept = await p.actions.saveCustom(p.itemId, custom as Record<string, never>);
      if (!kept.ok) customProblem = kept.error;
    }
    setServer(current);
    setClearPrice(false);
    setPriceText("");

    // the list as the person left it when they pressed Save: the controls are off while this runs, so it cannot change under us
    const snapshot = slots;
    const todo = snapshot.filter((s): s is Extract<Slot, { kind: "new" }> => s.kind === "new" && s.status !== "done");
    const uploaded = new Set<string>(snapshot.filter((s) => s.kind === "new" && s.status === "done").map((s) => s.photoId));
    let failed = 0;
    for (let n = 0; n < todo.length; n++) {
      setStep(say(words, "catalogue.save.photo", { n: n + 1, total: todo.length }));
      const r = await uploadOne(todo[n]);
      if (r.ok) {
        uploaded.add(todo[n].photoId);
        current = { ...current, photos: r.photos, photo_count: r.photos.length };
      } else failed++;
    }

    if (removed.length) {
      const left: string[] = [];
      for (const id of removed) {
        const out = await p.actions.remove(id);
        if (out.ok) current = out.item;
        else {
          left.push(id);
          setProblem({ text: out.error, ...(out.mfa ? { mfa: true } : {}) });
        }
      }
      setRemoved(left);
    }

    const live = new Set(current.photos.map((ph) => ph.id));
    const wanted = snapshot.map((s) => s.photoId).filter((id) => live.has(id) && (uploaded.has(id) || snapshot.some((x) => x.kind === "saved" && x.photoId === id)));
    const now = current.photos.map((ph) => ph.id);
    if (wanted.length >= 2 && wanted.length === now.length && wanted.some((id, i) => id !== now[i])) {
      setStep(say(words, "catalogue.save.order"));
      const out = await p.actions.reorder(p.itemId, wanted);
      if (out.ok) current = out.item;
      else setProblem({ text: out.error, ...(out.mfa ? { mfa: true } : {}) });
    }

    if (wantShown && !current.active && current.photos.length > 0) {
      setStep(say(words, "catalogue.save.show"));
      const out = await p.actions.save(p.itemId, { ...base, active: true });
      if (out.ok) current = out.item;
      else setProblem({ text: out.error, ...(out.mfa ? { mfa: true } : {}) });
    }
    setServer(current);
    setKnown((cur) => new Map([...cur, ...current.photos.map((ph) => [ph.id, ph] as const)]));
    setStep(null);
    setBusy(false);
    if (failed > 0 || customProblem) {
      setNote([failed > 0 ? say(words, "catalogue.saved.partial") : null, customProblem].filter(Boolean).join(" "));
      return;
    }
    go(`${p.base}/catalogue/${p.itemId}?saved=1`);
  }

  const trayRows: TraySlot[] = slots.map((s) => {
    if (s.kind === "saved") return { key: s.key, src: photoOf(s.photoId)?.thumb_url ?? null, fresh: false, status: "saved", percent: 0, error: null };
    return { key: s.key, src: s.stored?.thumb_url ?? s.preview, fresh: true, status: s.status, percent: s.percent, error: s.error };
  });
  const backHref = item ? `${p.base}/catalogue/${p.itemId}` : `${p.base}/catalogue`;
  const Fields = p.simple ? ItemFieldsSimple : ItemFieldsClassic;

  const photos = (
    <PhotoDrop labelledBy="cat-photos" disabled={busy} onFiles={(files) => void addFiles(files)}>
      <div>
        <h2 id="cat-photos" className="font-display text-xl font-bold">
          {say(words, "catalogue.form.photos")}
        </h2>
        <p className={help}>{say(words, "catalogue.form.photos.help")}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy || slots.length >= MAX_PHOTOS} onClick={() => takeRef.current?.click()} className={primary}>
          {say(words, "catalogue.photo.take")}
        </button>
        <button type="button" disabled={busy || slots.length >= MAX_PHOTOS} onClick={() => chooseRef.current?.click()} className="inline-flex min-h-11 items-center justify-center rounded-md border border-edge px-[18px] text-[15px] font-semibold hover:bg-surface-2 disabled:opacity-60">
          {say(words, "catalogue.photo.choose")}
        </button>
        <input ref={takeRef} type="file" accept={PHOTO_TYPES.join(",")} capture="environment" className="sr-only" tabIndex={-1} aria-hidden="true" data-input="take" onChange={(e) => void addFiles(e.target.files)} />
        <input ref={chooseRef} type="file" accept={PHOTO_TYPES.join(",")} multiple className="sr-only" tabIndex={-1} aria-hidden="true" data-input="choose" onChange={(e) => void addFiles(e.target.files)} />
      </div>
      {picked.length ? (
        <ul className={`${errorLine} list-none`} role="alert">
          {picked.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
      ) : null}
      {slots.length > 0 ? (
        <PhotoTray
          slots={trayRows}
          words={words}
          name={name.trim() || say(words, "catalogue.new.title")}
          disabled={busy}
          onMove={(from, to) => setSlots((cur) => moveItem(cur, from, to))}
          onRemove={removeAt}
          onRetry={() => void save()}
        />
      ) : null}
      {/* a photo makes the saree ready to be shown and the button says Publish: said here, beside the photo, with the way to keep it hidden (owner, 25 Dec 2026) */}
      {showActive && !item?.active ? (
        <p data-part="photo-shows" className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px] text-ink">
          <span>{say(words, "catalogue.photo.shows")}</span>
          <button type="button" disabled={busy} onClick={() => (setChosen((c) => ({ ...c, shown: true })), setActive(false))} className={quietButton}>
            {say(words, "catalogue.photo.hide")}
          </button>
        </p>
      ) : null}
    </PhotoDrop>
  );

  return (
    <FreshPhotos seconds={item ? soonestExpiry([item]) : null}>
      <form
        data-screen="catalogue-edit"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
        className="flex max-w-3xl flex-col gap-5"
      >
        {p.categories && p.actions.assignCategory ? <CategoryField words={words} categories={p.categories} current={item?.category?.id ?? null} onChange={setCatChoice} disabled={busy} /> : null}
        {product ? (
          <>
            {photos}
            <ItemFieldsProduct words={words} busy={busy} owner={owner} item={item} name={name} about={about} colours={colours} band={band} stock={stock} fields={p.fields} custom={custom} priceText={priceText} clearPrice={clearPrice} setName={setName} setAbout={setAbout} setColours={setColours} setBand={chooseBand} setStock={setStock} setCustom={setCustom} setPriceText={typePrice} setClearPrice={setClearPrice} />
          </>
        ) : (
        <Fields
          words={words}
          busy={busy}
          owner={owner}
          item={item}
          name={name}
          fabric={fabric}
          colours={colours}
          zari={zari}
          border={border}
          occasions={occasions}
          band={band}
          stock={stock}
          fields={p.fields}
          custom={custom}
          priceText={priceText}
          clearPrice={clearPrice}
          shown={showActive}
          setName={setName}
          setFabric={(f) => {
            setChosen((c) => ({ ...c, fabric: true }));
            setFabric(f);
          }}
          setColours={setColours}
          setZari={setZari}
          setBorder={setBorder}
          setOccasions={setOccasions}
          setBand={chooseBand}
          setStock={setStock}
          setCustom={setCustom}
          setPriceText={typePrice}
          setClearPrice={setClearPrice}
        />
        )}

        {product ? null : photos}

        {p.simple || product ? (
          <div className="rounded-xl border border-line p-4">
            <Tick label={<b className="font-semibold">{say(words, "catalogue.form.active")}</b>} sub={liveCount === 0 ? say(words, "catalogue.form.active.needs") : say(words, "catalogue.form.active.help")} checked={showActive} disabled={busy || liveCount === 0} onChange={(e) => {
                setChosen((c) => ({ ...c, shown: true }));
                setActive(e.target.checked);
              }} />
          </div>
        ) : (
        <div className="rounded-xl border border-line p-4">
          <label className="flex min-h-11 items-center gap-3 text-base font-semibold">
            <input type="checkbox" className="size-6 shrink-0 accent-brand-text" checked={showActive} disabled={busy || liveCount === 0} onChange={(e) => setActive(e.target.checked)} aria-describedby="cat-active-help" />
            {say(words, "catalogue.form.active")}
          </label>
          <p id="cat-active-help" className={help}>
            {liveCount === 0 ? say(words, "catalogue.form.active.needs") : say(words, "catalogue.form.active.help")}
          </p>
        </div>
        )}

        <div role="status" aria-live="polite" className="flex flex-col gap-2">
          {step ? <p className={okLine}>{step}</p> : null}
          {note ? <p className={okLine}>{note}</p> : null}
        </div>
        {problem ? (
          <div role="alert" className={`${errorLine} flex flex-col gap-1`}>
            <p>{problem.text}</p>
            {problem.mfa ? (
              <Link href="/app/security" className="font-semibold underline">
                {say(words, "today.err.mfa.link")}
              </Link>
            ) : null}
          </div>
        ) : null}

        <div className="sticky bottom-20 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface p-3 md:bottom-4">
          <button type="submit" disabled={busy} className={primary}>
            {busy ? say(words, "today.act.working") : say(words, p.v6 && showActive && !item?.active ? "catalogue.v6.publish" : "catalogue.save")}
          </button>
          <Link href={backHref} aria-disabled={busy} className={quiet}>
            {say(words, "today.act.cancel")}
          </Link>
        </div>
      </form>
    </FreshPhotos>
  );
}
