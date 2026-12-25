import Link from "next/link";
import type { ReactNode } from "react";

import { EmptyNext } from "../ds/EmptyNext";
import { StatusPill } from "../ds/StatusPill";
import { surface } from "../ui";
import { makeT, type Words } from "../words";
import type { PhoneKnows } from "@/lib/assistant-status/knows";
import { phoneDone } from "@/lib/packs/day-one-activation";
import type { AssistantStatus, Missing } from "@/lib/assistant-status/types";
import { fixHref, tabHref } from "./tabs";

const REQUIRED: readonly Missing[] = ["business_name", "phone_number"];

/** The tone the state's chip takes (the status colours of design system v6: green is done, blue is under way, grey is not started). */
export const STATE_PILL = { live: "completed", in_training: "transferred", not_live: "no_answer", paused: "no_answer" } as const;

/**
 * The "Go live" tab: where the assistant stands, the two things that are needed (a business name and a connected phone number, nothing else), what still runs on defaults (and that this is fine), and the Go live / Pause button again. A status that cannot be read is an empty state with its
 * next step, never a blank. `mock` says (in the owner's words, English only) that on staging going live changes the status and nothing else.
 */
export function GoLivePanel({ words, base, status, button, mock, knows = null, knowsFull = null }: { words?: Words; base: string; status: AssistantStatus | null; button: ReactNode; mock: boolean; /** what the phone assistant has to answer with (C1's phone-knows); null = no line */ knows?: PhoneKnows | null; /** the whole "What your assistant knows" list (planner, 25 Dec 2026): drawn in place of the one "can answer from" line, whose count contradicted Today's */ knowsFull?: ReactNode }) {
  const t = makeT(words);
  if (!status) {
    return <EmptyNext title={t("mya.g.unavailable.t")} text={t("mya.g.unavailable.d")} action={{ href: `${base}/settings?section=business`, label: t("mya.g.unavailable.go") }} />;
  }
  const live = status.state === "live";
  return (
    <section data-part="mya-golive-tab" aria-labelledby="mya-g-h" className={`${surface} flex flex-col gap-4`}>
      <div className="flex flex-wrap items-center gap-3">
        {/* the state is said ONCE, in the page's own header chip: a live assistant's card says what it does, and only what is true (calls are answered once the number works) */}
        <h2 id="mya-g-h" className="font-display text-xl font-semibold">
          {live ? t(phoneDone(status, status.missing) ? "mya.g.sub.live" : "mya.g.live.wait") : t("mya.g.title")}
        </h2>
      </div>
      {live ? null : <p className="m-0 text-base">{t(status.heldBySupport ? ("mya.g.sub.held" as "mya.g.sub.live") : (`mya.g.sub.${status.state}` as "mya.g.sub.live"))}</p>}
      {live && status.missing.length === 0 ? null : (
      <div>
        <p className="m-0 text-base font-semibold">{t("mya.g.need")}</p>
        <ul className="m-0 mt-2 flex list-none flex-col gap-1 p-0" data-part="mya-requirements">
          {REQUIRED.map((m) => {
            // ONE phone rule (planner, 19 Dec 2026): the phone is ticked only when C1's phone_number_state is "ready"; while it is being set up or checked it waits (Go live is still allowed when the API says so)
            const waiting = m === "phone_number" && !status.missing.includes(m) && !phoneDone(status, status.missing);
            const missing = status.missing.includes(m) || waiting;
            return (
              <li key={m} data-done={missing ? "false" : "true"} className="flex flex-wrap items-center gap-2 text-base">
                <span aria-hidden="true" className={missing ? "text-muted" : "text-green-text"}>
                  {missing ? "○" : "✓"}
                </span>
                <span>{t(`mya.missing.${m}` as "mya.missing.business_name")}</span>
                {waiting ? <span className="text-sm text-muted" data-part="phone-waiting">{t("mya.g.phone.waiting")}</span> : null}
                <span className="sr-only">{t(missing ? "mya.g.todo" : "mya.g.done")}</span>
                {missing && !waiting ? (
                  <Link href={fixHref(base, m)} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-2">
                    {t(`mya.missing.fix.${m}` as "mya.missing.fix.business_name")}
                  </Link>
                ) : null}
              </li>
            );
          })}
        </ul>
        <p className="mt-1 text-sm text-muted">{t("mya.missing.only")}</p>
      </div>
      )}
      {status.usingDefaults.length > 0 ? (
        <div data-part="mya-defaults-list">
          <p className="m-0 text-base font-semibold">{t("mya.g.defaults")}</p>
          <ul className="m-0 mt-1 flex list-none flex-wrap gap-2 p-0">
            {status.usingDefaults.map((p) => (
              <li key={p}>
                <Link href={tabHref(base, p === "voice" ? "voice" : p === "rules" ? "rules" : "knowledge")} className="inline-flex min-h-11 items-center rounded-md border border-edge bg-surface px-4 text-sm font-semibold hover:bg-surface-2">
                  {t(`mya.tab.${p === "voice" ? "voice" : p === "rules" ? "rules" : "knowledge"}` as "mya.tab.voice")}
                </Link>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-sm text-muted">{t("mya.g.defaults.fine")}</p>
        </div>
      ) : null}
      {knowsFull ?? (knows ? <KnowsLine knows={knows} base={base} t={t} /> : null)}
      {button ? <div className="flex flex-wrap items-start gap-3">{button}</div> : null}
      {live ? null : <p className="m-0 text-sm text-muted">{t("mya.g.note")}</p>}
      {mock ? (
        <p role="note" className="m-0 rounded-lg bg-surface-2 px-3 py-2 text-sm text-muted" data-part="mya-mock">
          {t("mya.g.mock")}
        </p>
      ) : null}
    </section>
  );
}

/** What is really missing (19 Dec 2026): items with prices already tell the assistant what the business sells, so "catalogue" is not asked for while price rows exist (an older API lists it whenever the catalogue is empty; C1 is changing that too). */
export const knowsMissing = (k: Pick<PhoneKnows, "missing" | "priceRows">): PhoneKnows["missing"] => (k.priceRows > 0 ? k.missing.filter((m) => m !== "catalogue") : k.missing);

/** What the assistant can answer from, naming only the parts that hold something. The items are the catalogue's and those of the owner's own lists. */
function canAnswer(k: PhoneKnows, t: ReturnType<typeof makeT>): string {
  const part = (name: "prices" | "items" | "answers", n: number) => (n === 0 ? [] : [n === 1 ? t(`mya.knows.one.${name}`) : t(`mya.knows.many.${name}`, { n })]);
  return t("mya.knows.from", { parts: [...part("prices", k.priceRows), ...part("items", k.catalogueItems + k.listItems), ...part("answers", k.faqAnswers)].join(", ") });
}

/** ONE quiet line (the neutral notice: a dot and a grey sentence between hairlines): what the assistant can answer from, or the first thing to add, with a link to where to add it. */
function KnowsLine({ knows, base, t }: { knows: PhoneKnows; base: string; t: ReturnType<typeof makeT> }) {
  const first = knowsMissing(knows)[0];
  const href = first === "price_list" ? `${base}/what-you-sell` : first === "catalogue" ? `${base}/catalogue` : tabHref(base, "knowledge");
  return (
    <p data-part="mya-knows" data-ready={first ? "false" : "true"} className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 border-y border-line py-3 text-[15px] text-muted">
      <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${first ? "bg-brand" : "bg-green-text"}`} />
      <span className="min-w-0 flex-1">{first ? t(`mya.knows.${first}` as "mya.knows.price_list") : canAnswer(knows, t)}</span>
      {first ? (
        <Link href={href} className="inline-flex min-h-11 items-center font-semibold text-ink underline underline-offset-2">
          {t(`mya.knows.go.${first}` as "mya.knows.go.price_list")}
        </Link>
      ) : null}
    </p>
  );
}
