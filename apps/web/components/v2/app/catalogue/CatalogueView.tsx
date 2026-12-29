import Link from "next/link";

import { COLOURS, FABRICS, OCCASIONS, PRICE_BANDS, type ItemSummary } from "@/lib/api/catalogue";

import { filtersOpen } from "@/lib/screens/flag";

import { EmptyNext } from "../ds/EmptyNext";
import { PageHeader } from "../ds/PageHeader";
import { OrbMark } from "../mark/OrbMark";
import { say, type TodayWords } from "../today/today-words";
import type { Role } from "../today/types";
import { card, field, primary, secondary } from "../visits/styles";
import { CatalogueFiltersSimple } from "./CatalogueFiltersSimple";
import { FreshPhotos } from "./FreshPhotos";
import { CategoryBar, type Chip } from "./CategoryBar";
import type { CategoryActions } from "./ManageCategories";
import { SelectShell } from "./SelectMode";
import type { PutActions } from "./SelectLive";
import type { Categories } from "@/lib/api/categories";
import { priceText } from "@/lib/chats/photos";
import type { ManyActions } from "./catalogue-types";
import { Photo } from "./Photo";
import { ItemCard, aboutLine, vocab } from "./ItemCard";
import { bandText, STOCK_CHOICES, activeFilters, badgesOf, priceOf, hrefFor, isFiltered, soonestExpiry, toggled, type CatalogueQuery } from "./catalogue-logic";

export type CatalogueViewProps = { /** Design system v6 (DESIGN_V6): the page header with the "?" and the main button, a line about drafts, an Edit link on each saree and an empty page that shows its next step. */ ds?: boolean; /** The page's H1: its menu row's word (owner rule, 6 Nov: the H1 is the menu's word); null = the view's own. */ title?: string | null;
  /** The "?" tip of the screen (job BT): drawn under the heading. */
  help?: React.ReactNode;
  base: string;
  words: TodayWords;
  role: Role;
  query: CatalogueQuery;
  /** null = the catalogue could not be read. */
  items: readonly ItemSummary[] | null;
  /** More items exist: the API's cursor for the link (also null when the page has read as many as it will). */
  more: string | null;
  /** this page was reached through "Show more": the numbers below count the sarees on the page only */
  paged?: boolean;
  /** app v4 (part 6): what is running low, drawn under the heading (the page reads and builds it). */
  top?: React.ReactNode;
  /** The customer a saree is being chosen for (the lead page's "Send a saree"), kept on every link. */
  lead: { leadId: string; label: string } | null;
  /** JOBS (the simplicity pass): the search and the filters are one card of plain sentences ("Show all sarees, made of any fabric."), the colour, occasion and price under "More choices" */
  simple?: boolean;
  /** A business type with `photo_items`: no fabric and no occasion to filter by. */
  product?: boolean;
  /** "Select" above the photos and the list: send several items to one customer (null/absent = not offered: a person who may not write to customers) */
  many?: ManyActions | null;
  /** the Owner or an Admin presses Send: one press sends when the rules allow it */
  sendNow?: boolean;
  /** the shop's own categories (C1, 998866): chips as a view, the manage window, "Put in a category"; null = not offered (switched off, or the API has none) */
  cats?: { data: Categories; chips: readonly Chip[]; actions: CategoryActions | null; put: PutActions | null; current: { id: string; name: string } | "none" | null; noneHref: string } | null;
};

const chipClass = (on: boolean) =>
  `inline-flex min-h-11 items-center gap-1.5 rounded-md border px-4 text-base leading-tight ${on ? "border-brand-edge bg-brand-bg font-semibold text-brand-text" : "border-edge font-medium text-ink hover:bg-surface-2"}`;

function Chip({ href, on, children, words }: { href: string; on: boolean; children: React.ReactNode; words: TodayWords }) {
  return (
    <Link href={href} data-chip={on ? "on" : "off"} className={chipClass(on)}>
      {children}
      {on ? <span className="sr-only"> ({say(words, "catalogue.chip.on")})</span> : null}
    </Link>
  );
}

/** The catalogue page (job BC): search, filters as chips, the photo grid. It only draws what the server read; a catalogue that could not be read says so in its place. */
export function CatalogueView({ ds = false, title = null, base, words, role, query, items, more, paged = false, lead, help, top = null, simple = false, product = false, many = null, sendNow = false, cats = null }: CatalogueViewProps) {
  const admin = role === "owner" || role === "admin";
  const leadId = lead?.leadId ?? null;
  const link = (q: CatalogueQuery) => hrefFor(base, q, { lead: leadId });
  const filters = activeFilters(query);
  // the first-saree call to action stands alone: the header button would only say the same thing twice
  const firstSaree = items !== null && items.length === 0 && !isFiltered(query);
  const drafts = ds && admin && items !== null ? items.filter((i) => !i.active).length : 0;
  // the list is only part of the sarees (more follow, or this page came through "Show more"): the numbers say "these", never "so far" or all
  const partial = more !== null || paged;
  const told = drafts > 0 ? (items ?? []).filter((i) => !i.active && i.assistant_may_tell === true).length : 0;
  const addButton = admin && !firstSaree ? (
    <Link href={`${base}/catalogue/new`} className={primary}>
      {say(words, "catalogue.add")}
    </Link>
  ) : null;
  const group = (id: string, titleKey: string, chips: React.ReactNode) => (
    <fieldset key={id} className="flex min-w-0 flex-col gap-2 border-0 p-0">
      <legend className="mb-1 text-sm font-semibold">{say(words, titleKey)}</legend>
      <div className="flex flex-wrap gap-2">{chips}</div>
    </fieldset>
  );
  return (
    <FreshPhotos seconds={items ? soonestExpiry(items) : null}>
      <div data-screen="catalogue" className="flex flex-col gap-5">
        {ds ? <PageHeader title={title ?? say(words, "nav.item.m-catalogue")} sub={say(words, "catalogue.v6.sub")} right={<>{help}{addButton}</>} /> : null}
        {ds ? null : <header className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 flex-col gap-1">
            <h1 className="font-display text-[26px] font-semibold leading-[1.15] md:text-4xl md:leading-[1.1]">{title ?? say(words, "nav.item.m-catalogue")}</h1>
            <p className="text-base text-muted">{say(words, "catalogue.sub")}</p>
          </div>
          {admin && !firstSaree ? (
            <Link href={`${base}/catalogue/new`} className={primary}>
              {say(words, "catalogue.add")}
            </Link>
          ) : null}
        </header>}
        {ds ? null : help}
        {top}
        {drafts > 0 ? (
          <p data-note="drafts" className="rounded-xl bg-surface-2 px-4 py-3 text-base">
            {say(words, partial ? "catalogue.v6.drafts.page" : "catalogue.v6.drafts", { n: drafts })}
            {told > 0 ? ` ${say(words, "catalogue.v6.drafts.told", { n: told })}` : ""}
          </p>
        ) : null}

        {lead ? (
          <p data-note="lead" className="rounded-xl bg-surface-2 px-4 py-3 text-base">
            {say(words, "catalogue.picking", { who: lead.label })}
          </p>
        ) : null}

        {cats ? <CategoryBar words={words} chips={cats.chips} categories={cats.data} actions={cats.actions} /> : null}
        {cats?.current ? (
          <h2 data-part="category-heading" className="m-0 font-display text-2xl font-bold leading-tight text-ink">
            {cats.current === "none" ? say(words, "catalogue.cat.heading.none") : cats.current.name}
          </h2>
        ) : null}
        {cats?.current && items !== null && items.length === 0 ? (
          <p data-part="category-empty" className="m-0 flex flex-wrap items-center gap-3 text-base text-muted">
            {cats.current === "none" ? say(words, "catalogue.cat.none.empty") : say(words, "catalogue.cat.empty", { name: cats.current.name })}
            {cats.current !== "none" && cats.actions ? (
              <Link href={cats.noneHref} className={secondary}>
                {say(words, "catalogue.cat.empty.go")}
              </Link>
            ) : null}
          </p>
        ) : null}

        {simple ? (
          <CatalogueFiltersSimple product={product} base={base} words={words} query={query} leadId={leadId} effect={items && items.length > 0 ? say(words, "jobs.pg.cat.effect", { what: partial ? say(words, "catalogue.results.more", { n: items.length }) : say(words, items.length === 1 ? "catalogue.results.one" : "catalogue.results.other", { n: items.length }) }) : null} />
        ) : (
          <>
        <form method="get" action={`${base}/catalogue`} role="search" className="flex flex-wrap items-end gap-3">
          {query.fabric ? <input type="hidden" name="fabric" value={query.fabric} /> : null}
          {query.colours.length ? <input type="hidden" name="colour" value={query.colours.join(",")} /> : null}
          {query.occasions.length ? <input type="hidden" name="occasion" value={query.occasions.join(",")} /> : null}
          {query.bands.length ? <input type="hidden" name="band" value={query.bands.join(",")} /> : null}
          {query.stock ? <input type="hidden" name="stock" value={query.stock} /> : null}
          {query.category ? <input type="hidden" name="category" value={query.category} /> : null}
          {leadId ? <input type="hidden" name="lead" value={leadId} /> : null}
          <div className="min-w-48 flex-1">
            <label htmlFor="catalogue-q" className="mb-1.5 block text-sm font-semibold">
              {say(words, "catalogue.search.label")}
            </label>
            <input id="catalogue-q" name="q" type="search" maxLength={100} defaultValue={query.q} placeholder={say(words, "catalogue.search.placeholder")} className={field} />
          </div>
          <button type="submit" className={secondary}>
            {say(words, "catalogue.search.go")}
          </button>
        </form>

        <details open={filters > 0} className="rounded-xl border border-line bg-surface">
          <summary className="flex min-h-11 cursor-pointer items-center px-4 text-base font-semibold">{filters > 0 ? say(words, "catalogue.filters.count", { n: filters }) : say(words, "catalogue.filters")}</summary>
          <div className="flex flex-col gap-4 border-t border-line p-4">
            {group(
              "stock",
              "catalogue.filter.stock",
              STOCK_CHOICES.map((s) => (
                <Chip key={s} words={words} on={query.stock === s} href={link(toggled(query, "stock", s))}>
                  {say(words, `catalogue.stock.${s}`)}
                </Chip>
              )),
            )}
            {product ? null : group(
              "fabric",
              "catalogue.filter.fabric",
              FABRICS.map((f) => (
                <Chip key={f} words={words} on={query.fabric === f} href={link(toggled(query, "fabric", f))}>
                  {vocab(words, "fabric", f, f)}
                </Chip>
              )),
            )}
            {group(
              "colour",
              "catalogue.filter.colour",
              COLOURS.map((c) => (
                <Chip key={c} words={words} on={query.colours.includes(c)} href={link(toggled(query, "colour", c))}>
                  {vocab(words, "colour", c, c)}
                </Chip>
              )),
            )}
            {product ? null : group(
              "occasion",
              "catalogue.filter.occasion",
              OCCASIONS.map((o) => (
                <Chip key={o} words={words} on={query.occasions.includes(o)} href={link(toggled(query, "occasion", o))}>
                  {vocab(words, "occasion", o, o)}
                </Chip>
              )),
            )}
            {group(
              "band",
              "catalogue.filter.band",
              PRICE_BANDS.map((b) => (
                <Chip key={b} words={words} on={query.bands.includes(b)} href={link(toggled(query, "band", b))}>
                  {bandText(words, b)}
                </Chip>
              )),
            )}
          </div>
        </details>
          </>
        )}
        {isFiltered(query) ? (
          <p>
            <Link href={hrefFor(base, { q: "", fabric: null, colours: [], occasions: [], bands: [], stock: null }, { lead: leadId })} className="inline-flex min-h-11 items-center text-base font-semibold text-brand-text hover:underline">
              {say(words, "catalogue.clear")}
            </Link>
          </p>
        ) : null}

        {items === null ? (
          <div role="alert" className={`${card} flex-row items-center`} data-state="error">
            <OrbMark px={56} mood={"resting"} className="size-14" />
            <div>
              <p className="font-semibold">{say(words, "frame.notyet")}</p>
              <p className="text-sm text-muted">{say(words, "catalogue.error.body")}</p>
            </div>
          </div>
        ) : items.length === 0 ? (
          isFiltered(query) ? (
            // an open category with nothing else narrowing it says so above ("Beds is empty"); never "no match" and never "add your first"
            cats?.current && query.q === "" && activeFilters(query) === 0 ? null : (
              <div className={`${card} flex-row items-center`} data-state="nomatch">
                <OrbMark px={56} mood={"idle"} className="size-14" />
                <div>
                  <p className="font-semibold">{say(words, "catalogue.nomatch.title")}</p>
                  <p className="text-sm text-muted">{say(words, "catalogue.nomatch.body")}</p>
                </div>
              </div>
            )
          ) : ds && admin ? (
            <EmptyNext title={say(words, "catalogue.empty.title")} text={say(words, "catalogue.empty.admin")} action={{ href: `${base}/catalogue/new`, label: say(words, "catalogue.add") }} />
          ) : (
            <div className={`${card} items-start`} data-state="empty">
              <div className="flex items-center gap-3">
                <OrbMark px={64} mood={"idle"} className="size-16" />
                <h2 className="font-display text-2xl font-bold leading-tight">{say(words, "catalogue.empty.title")}</h2>
              </div>
              <p className="text-base text-muted">{say(words, admin ? "catalogue.empty.admin" : "catalogue.empty.other")}</p>
              {admin ? (
                <Link href={`${base}/catalogue/new`} className={primary}>
                  {say(words, "catalogue.add")}
                </Link>
              ) : null}
            </div>
          )
        ) : (
          <SelectShell put={cats?.put ?? null} words={words} labels={[say(words, "catalogue.sel.start"), say(words, "catalogue.sel.loading"), say(words, "catalogue.sel.loaderr")]} actions={many} items={items.map((i) => ({ id: i.id, name: i.name, coverId: i.cover?.id ?? null, thumb: i.cover?.thumb_url ?? null, price: i.price_paise !== null ? priceText(i.price_paise) : null }))} sendNow={sendNow} outboxHref={`${base}/outbox`}>
            {simple ? null : <p className="text-sm text-muted" aria-live="polite">
              {partial ? say(words, "catalogue.results.more", { n: items.length }) : say(words, items.length === 1 ? "catalogue.results.one" : "catalogue.results.other", { n: items.length })}
            </p>}
            {filtersOpen() ? (
              <nav aria-label={say(words, "catalogue.view.label")} data-part="view-switch" className="flex gap-1 text-[15px]">
                {([["photos", say(words, "catalogue.view.photos"), { ...query, view: undefined }], ["list", say(words, "catalogue.view.list"), { ...query, view: "list" as const }]] as const).map(([k, label, q]) => {
                  const on = (query.view === "list") === (k === "list");
                  return (
                    <Link key={k} href={hrefFor(base, q, { lead: leadId })} aria-current={on ? "true" : undefined} className={`inline-flex min-h-11 items-center rounded-lg border px-4 ${on ? "border-ink font-semibold text-ink" : "border-line text-muted"}`}>
                      {label}
                    </Link>
                  );
                })}
              </nav>
            ) : null}
            {filtersOpen() && query.view === "list" ? (
              <ul data-list="items" className="m-0 flex list-none flex-col border-t border-ink p-0">
                {items.map((item) => (
                  <li key={item.id} data-item-row={item.id} className="relative border-b border-line">
                    <Link href={`${base}/catalogue/${item.id}${leadId ? `?lead=${leadId}` : ""}`} className="flex min-h-14 items-center gap-3 py-3">
                      <span className="block size-12 shrink-0 overflow-hidden rounded-lg bg-surface-2">
                        {item.cover ? <Photo src={item.cover.thumb_url ?? null} width={4} height={4} alt="" words={words} shape="square" /> : null}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[17px] font-semibold text-ink">{item.name}</span>
                        <span className="block truncate text-[15px] text-muted">{aboutLine(words, item)}</span>
                      </span>
                      <span className="shrink-0 text-right text-[15px]">
                        <span className="block font-semibold text-ink">{priceOf(item, words)}</span>
                        {badgesOf(item).map((b) => (
                          <span key={b} data-badge={b} className="block text-sm text-muted">
                            {say(words, b === "inactive" ? "catalogue.v6.draft" : `catalogue.stock.${b}`)}
                          </span>
                        ))}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
            <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-4" data-grid="items">
              {items.map((item, i) => (
                <ItemCard key={item.id} item={item} words={words} eager={i < 2} href={`${base}/catalogue/${item.id}${leadId ? `?lead=${leadId}` : ""}`} edit={ds && admin ? `${base}/catalogue/${item.id}/edit` : null} />
              ))}
            </ul>
            )}
            {more ? (
              <p>
                <Link href={hrefFor(base, query, { lead: leadId, after: more })} className={secondary}>
                  {say(words, "catalogue.more")}
                </Link>
              </p>
            ) : null}
          </SelectShell>
        )}
      </div>
    </FreshPhotos>
  );
}
