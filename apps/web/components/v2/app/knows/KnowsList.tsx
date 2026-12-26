import { Check } from "lucide-react";
import Link from "next/link";

import { clockWord } from "@/lib/jobs/clock-words";
import type { Knows, KnowsItem, KnowsKey, Week, Weekday } from "@/lib/api/assistant-knows";
import { formatRupeesShort } from "@/lib/money";

import { cardBox } from "../Card";
import { tabHref } from "../my-assistant/tabs";
import { stepHref } from "../today/v6/day-one/steps";
import { btnQuiet, link } from "../ui";

/** A link on its own line under a known fact ("Change", "Add the map link"): the shared link is inline-flex and 44 px tall, which put it straight after the words with no space and pushed the words below their tick (walkthrough, 23 Dec). */
const ownLine = `${link.replace("inline-flex", "flex")} w-fit text-[15px]`;
import { makeT, type Say, type Words } from "../words";

/** The words these parts need: `wordsFor(lang, KNOWS_WORDS)`. */
export const KNOWS_WORDS = ["knows.", "sv6.hours."] as const;

/**
 * Where each missing thing is added (existing screens). The address is on the Settings cards, not in the older `?section=business` form (name, town, languages). "Never say" and "who it will check with" are both in Voice & tone.
 * `hasCatalogue`: the business type has a catalogue page; every other type adds what it sells on "What you sell".
 */
export function knowsHref(key: KnowsKey, base: string, hasCatalogue = false): string {
  switch (key) {
    case "name_town":
      return `${base}/settings?section=business`;
    case "address_map":
      return `${base}/settings/all`;
    case "hours":
      return `${base}/visits?view=hours`;
    case "sells":
      return stepHref("catalogue", base, hasCatalogue);
    case "prices":
      return `${base}/what-you-sell`;
    case "never_promise":
    case "call_back":
      return tabHref(base, "voice");
  }
}

/** "Mon–Sat 09:00–19:00 · Sun Closed": neighbouring days with the same hours are one part. */
function hoursText(week: Week, t: Say): string {
  const parts: { from: string; to: string; at: string }[] = [];
  // (the parser builds the week from Monday to Sunday)
  for (const d of Object.keys(week) as Weekday[]) {
    const h = week[d];
    const at = h ? `${clockWord(h.open)}–${clockWord(h.close)}` : t("sv6.hours.closed");
    const last = parts.at(-1);
    if (last?.at === at) last.to = d;
    else parts.push({ from: d, to: d, at });
  }
  return parts.map((p) => `${t(`sv6.hours.${p.from}`)}${p.to === p.from ? "" : `–${t(`sv6.hours.${p.to}`)}`} ${p.at}`).join(" · ");
}

/** The fact in the person's language; null = only the name of the thing is shown. The server's own sentence is English, so only an English screen falls back to it. */
export function factText({ key, fact, summary }: KnowsItem, t: Say, lang: string): string | null {
  switch (fact?.kind) {
    case "name":
      return fact.town ? `${fact.name}, ${fact.town}` : fact.name;
    case "address":
      return null;
    case "hours":
      return hoursText(fact.week, t);
    case "prices": {
      const from = formatRupeesShort(fact.fromPaise);
      return fact.fromPaise === fact.upToPaise ? from : t("knows.fact.range", { from, to: formatRupeesShort(fact.upToPaise) });
    }
    case "count":
      return t(`knows.fact.${key}.${fact.count === 1 ? "one" : "many"}`, { n: fact.count.toLocaleString("en-IN") });
    case "person":
      return fact.name;
    default:
      return lang === "en" ? summary : null;
  }
}

/**
 * Who calls back when a customer asks for a person (owner feedback, 23 Dec 2026): a wording choice of Talk training (`follow_up_with`), never something missing. C1's `choice` decides when it is there (saved or the
 * business type's default); an older answer's word "owner" = the owner, any other name = the typed name. No detail at all = "choose who calls back" (planner, 23 Dec: never a guess).
 */
export function callBackWho(item: KnowsItem | undefined): { who: "team" | "owner" | "choose" } | { who: "name"; name: string } {
  const fact = item?.fact?.kind === "person" ? item.fact : null;
  if (fact?.who === "owner" || fact?.who === "team") return { who: fact.who };
  if (fact?.who === "name") return { who: "name", name: fact.name }; // (only the choice "name" ever prints the name: a typed name that reads "owner" stays the typed name)
  // no choice (an older answer, or a word this screen does not know): the raw word "owner" or "team" of a shop that never chose (planner, #1709) is worded, never printed, in any case
  const word = fact?.name.trim().toLowerCase();
  if (word === "owner" || word === "team") return { who: word };
  return fact ? { who: "name", name: fact.name } : { who: "choose" };
}
/** What is still missing: never who calls back. */
export const missingOf = (items: readonly KnowsItem[]): KnowsItem[] => items.filter((i) => !i.known && i.key !== "call_back");

/** What only the Owner may change (the address and its map link, what not to promise, who calls back): an Admin sees the item and "Ask the owner", no button (and on who calls back, no "Change"). */
const OWNER_ONLY: ReadonlySet<KnowsKey> = new Set(["address_map", "never_promise", "call_back"]);
type Props = { knows: Knows | null; words: Words; lang: string; base: string; hasCatalogue?: boolean; /** false for an Admin (default true) */ owner?: boolean; /** Today: only what is missing, under the card's one heading (planner, 25 Dec 2026) */ onlyMissing?: boolean; /** My assistant's Overview: every line with its Change link, the notes line, under the section's one heading */ full?: boolean };

/**
 * "Still missing / Your assistant knows" (22 Dec 2026): what a phone call can already answer from, and one button for each thing that is missing. No box and no main heading of its own, so the last screen of the guided setup can hold it.
 * Nothing at all when there is no answer (`knows` null); a plain "can't check now" line when the API says it cannot tell. No state and no server import: it draws on the server and in a client screen. The caller shows it to Owner and Admin only.
 */
export function KnowsList({ knows, words, lang, base, hasCatalogue = false, owner = true, onlyMissing = false, full = false }: Props) {
  const t = makeT(words);
  if (!knows) return null;
  if (!knows.available)
    return (
      <p data-part="knows-unavailable" className="m-0 text-base text-muted">
        {t("knows.unavailable")}
      </p>
    );
  const missing = missingOf(knows.items);
  const known = knows.items.filter((i) => i.known || i.key === "call_back");
  return (
    <div data-part="knows-list" className="flex min-w-0 flex-col gap-4">
      {missing.length > 0 ? (
        <div data-part="knows-missing">
          {onlyMissing || full ? null : <h3 className="m-0 text-base font-bold text-ink">{t("knows.missing")}</h3>}
          <ul className="m-0 mt-1 flex list-none flex-col divide-y divide-line p-0">
            {missing.map(({ key }) => (
              <li key={key} data-item={key} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0 break-words text-base text-ink">
                  {t(`knows.item.${key}`)}
                  {/* the full list has one heading, "What your assistant knows": a line it does NOT know says so itself */}
                  {full ? <span className="block text-sm text-muted">{t("knows.missing.one")}</span> : null}
                </span>
                {owner || !OWNER_ONLY.has(key) ? (
                  <Link href={knowsHref(key, base, hasCatalogue)} aria-label={`${t("knows.add")}: ${t(`knows.item.${key}`)}`} className={`${btnQuiet} shrink-0`}>
                    {t("knows.add")}
                  </Link>
                ) : (
                  <span data-part="knows-ask-owner" className="shrink-0 text-sm text-muted">
                    {t("knows.ask_owner")}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {known.length > 0 && !onlyMissing ? (
        <div data-part="knows-known">
          {full ? null : <h3 className="m-0 text-base font-bold text-ink">{t("knows.known")}</h3>}
          <ul className="m-0 mt-1 flex list-none flex-col gap-1.5 p-0">
            {known.map((item) => {
              if (item.key === "call_back") {
                const c = callBackWho(item);
                return (
                  <li key={item.key} data-item={item.key} data-who={c.who} className="flex items-start gap-2 text-[15px]">
                    <Check aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-green-text" />
                    <div className="min-w-0 break-words">
                      <span className="text-ink">{c.who === "name" ? t("knows.call_back.name", { name: c.name }) : t(`knows.call_back.${c.who}`)}</span>
                      {owner ? (
                        <Link href={knowsHref("call_back", base)} data-part="knows-change" aria-label={`${t("knows.change")}: ${t("knows.call_back.change")}`} className={ownLine}>
                          {t("knows.change")}
                        </Link>
                      ) : null}
                    </div>
                  </li>
                );
              }
              // no count beside what you sell and the prices (two reads counted differently: "20 items" here, "42 items" there; planner, 25 Dec 2026)
              const fact = item.key === "sells" || item.key === "prices" ? null : factText(item, t, lang);
              // the map link is said to be there only when the API says so
              const mapSet = item.fact?.kind === "address" ? item.fact.mapSet : null;
              const name = item.key === "address_map" && mapSet !== true ? "knows.item.address" : `knows.item.${item.key}`;
              return (
                <li key={item.key} data-item={item.key} className="flex items-start gap-2 text-[15px]">
                  <Check aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-green-text" />
                  <div className="min-w-0 break-words">
                    <span className="text-ink">{t(name)}</span>
                    {fact ? <span className="text-muted">: {fact}</span> : null}
                    {mapSet === false && owner ? (
                      <Link href={knowsHref("address_map", base)} data-part="knows-map" className={ownLine}>
                        {t("knows.map.add")}
                      </Link>
                    ) : full && (owner || !OWNER_ONLY.has(item.key)) ? (
                      <Link href={knowsHref(item.key, base, hasCatalogue)} data-part="knows-change" aria-label={`${t("knows.change")}: ${t(name)}`} className={ownLine}>
                        {t("knows.change")}
                      </Link>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
      {knows.notesFit ? (
        full ? (
          // the notes as one plain line with its Change link (never a count of characters)
          <p data-part="knows-notes-line" className="m-0 flex items-start gap-2 text-[15px]">
            <Check aria-hidden="true" className="mt-0.5 size-5 shrink-0 text-green-text" />
            <span className="min-w-0">
              <span className="text-ink">{t("knows.notes.line")}</span>
              {owner ? (
                <Link href={`${tabHref(base, "knowledge")}#about`} data-part="knows-change" aria-label={`${t("knows.change")}: ${t("knows.notes.line")}`} className={ownLine}>
                  {t("knows.change")}
                </Link>
              ) : null}
            </span>
          </p>
        ) : null
      ) : (
        <Link href={`${tabHref(base, "knowledge")}#about`} data-part="knows-notes" className={link}>
          {t("knows.notes")}
        </Link>
      )}
    </div>
  );
}

/**
 * Today's card (planner, 25 Dec 2026: it stayed for ever, also with every line ticked): only while an item is missing, and then only those lines with their links, under ONE heading.
 * Notes that are too long for calls do not keep it (26 Dec 2026: a shop with nothing missing read "Still missing" every day); My assistant says that.
 * When nothing is missing it is gone; the full list is on My assistant.
 */
export function KnowsCard(props: Props) {
  const { knows, words } = props;
  if (!knows?.available) return null;
  if (missingOf(knows.items).length === 0) return null;
  return (
    <section data-part="knows-card" aria-labelledby="knows-h" className={`${cardBox} mt-4 flex flex-col gap-3`}>
      <h2 id="knows-h" className="m-0 text-[20px] font-bold text-ink">
        {makeT(words)("knows.title.missing")}
      </h2>
      <KnowsList {...props} onlyMissing />
    </section>
  );
}

/** My assistant's Overview (planner, 25 Dec 2026): the whole list under ONE heading, the missing things first, every line with its Change link, the notes as one line. */
export function KnowsOverview(props: Props) {
  if (!props.knows?.available) return null;
  return (
    <section data-part="knows-overview" aria-labelledby="knows-all-h" className="flex flex-col gap-3 border-y border-line py-4">
      <h2 id="knows-all-h" className="m-0 text-[18px] font-bold text-ink">
        {makeT(props.words)("knows.title.full")}
      </h2>
      <KnowsList {...props} full />
    </section>
  );
}
