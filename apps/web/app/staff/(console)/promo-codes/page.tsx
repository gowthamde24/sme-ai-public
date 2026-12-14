import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { PROMO_FILTERS, PROMO_OUTCOMES, type PromoFilter, type PromoOutcome, type PromoState, canWritePromo, filterPromos, promoState, readPromos } from "@/lib/staff/promo";
import { TEXT } from "@/lib/staff/words";

import { createPromoAction, promoStatusAction } from "../../promo-actions";

export const metadata: Metadata = { title: "Promo codes · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
const STATE: Record<PromoState, { label: string; tone: string }> = { active: { label: "Active", tone: "ok" }, paused: { label: "Paused", tone: "warn" }, not_started: { label: "Not started", tone: "" }, expired: { label: "Expired", tone: "" }, used_up: { label: "Used up", tone: "" } };
const FILTER_LABEL: Record<PromoFilter, string> = { all: "All", active: "Active", paused: "Paused", expired: "Expired", used_up: "Used up" };
const DONE: Record<PromoOutcome, { ok: boolean; text: string }> = {
  created: { ok: true, text: "The code is made. Give it to the business; it adds free credit when they type it under Billing." },
  paused: { ok: true, text: "The code is paused: nobody can use it until you resume it." },
  resumed: { ok: true, text: "The code works again." },
  invalid: { ok: false, text: "Something in the form is not right: the code is 4 to 20 letters or digits, the credit ₹1 to ₹50,000, a note of 3 to 300 characters. Nothing changed." },
  exists: { ok: false, text: "That code is taken. Choose another word, or leave it empty for a random one." },
  already: { ok: false, text: "It was already like that. Nothing changed." },
  not_allowed: { ok: false, text: "Your role cannot do that. Nothing changed." },
  failed: { ok: false, text: "That did not go through. Nothing changed; try again in a minute." },
  signed_out: { ok: false, text: "You were signed out." },
};

/**
 * Staff console, "Promo codes" (owner, 14 Dec 2026: managed ONLY here; C1's docs/contracts/promo-codes.md). Owner and support make and pause codes; finance reads. The list with uses left and a search and filter
 * (active, paused, expired, used up); create a code (a word or a random one, the credit in rupees, how many uses, until when, optionally for one e-mail, a note); pause or resume with a reason; who used it. A code adds FREE
 * credit (spent first, never refunded, no invoice). No authenticator code per action. Plain server-action forms: no script on the page.
 */
export default async function PromoCodesPage({ searchParams }: PageProps<"/staff/promo-codes">) {
  const state = await loadStaff();
  if (!state.ok) return null;
  const { overview, keep } = state.data;
  if (overview.role === "viewer") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const got = await readPromos(overview.role);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  const q = await searchParams;
  const filter: PromoFilter = typeof q.filter === "string" && (PROMO_FILTERS as readonly string[]).includes(q.filter) ? (q.filter as PromoFilter) : "all";
  const search = typeof q.q === "string" ? q.q.slice(0, 40) : "";
  const done = typeof q.done === "string" && (PROMO_OUTCOMES as readonly string[]).includes(q.done) ? DONE[q.done as PromoOutcome] : null;
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const href = (f: PromoFilter) => `/staff/promo-codes?${new URLSearchParams({ ...(f !== "all" ? { filter: f } : {}), ...(search ? { q: search } : {}), ...(role ? { role } : {}) }).toString()}`;
  const write = canWritePromo(overview.role);
  const now = Date.parse(overview.generatedAt) || 0; // the time of this read (a page draws the same on every render)
  return (
    <>
      <Topbar title="Promo codes" envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="promo-codes">
        {done ? (
          <p role="status" className="sc-card sc-pad" data-part="promo-done">
            <span className={`sc-pill ${done.ok ? "ok" : "bad"}`}>{done.ok ? "Done" : "Not done"}</span> {done.text}
          </p>
        ) : null}
        {!got.ok ? (
          <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />
        ) : (
          <>
            <section className="sc-card sc-pad" aria-label="Codes" data-part="promo-list">
              <h2 className="sc-h2">Codes</h2>
              <p className="sc-note">A code adds free credit to a business&apos;s balance when its owner types it under Billing. Free credit is spent first, is never refunded and has no invoice. Customers never see the list.</p>
              <form className="sc-find" action="/staff/promo-codes" method="get" role="search">
                {role ? <input type="hidden" name="role" value={role} /> : null}
                {filter !== "all" ? <input type="hidden" name="filter" value={filter} /> : null}
                <input className="sc-input" name="q" defaultValue={search} placeholder="Code or note" aria-label="Find a code" maxLength={40} />
                <button className="sc-btn" type="submit">Find</button>
              </form>
              <nav className="sc-chips" aria-label="Show">
                {PROMO_FILTERS.map((f) => (
                  <Link key={f} className="sc-chip" href={href(f)} aria-current={f === filter ? "true" : undefined} prefetch={false}>{FILTER_LABEL[f]}</Link>
                ))}
              </nav>
              {(() => {
                const shown = filterPromos(got.data, filter, search, now);
                if (shown.length === 0) return <p className="sc-mut sc-quiet">No codes here.</p>;
                return (
                  <ul className="sc-rows">
                    {shown.map((p) => {
                      const s = STATE[promoState(p, now)];
                      const left = Math.max(0, p.maxRedemptions - p.redeemedCount);
                      return (
                        <li key={p.code} data-code={p.code}>
                          <div>
                            <b>{p.code}</b> <span className={`sc-pill ${s.tone}`}>{s.label}</span>
                            <small className="sc-mut">
                              {rupees(p.creditPaise)} free credit{p.creditDays ? `, lasts ${p.creditDays} days` : ""} · used {p.redeemedCount} of {p.maxRedemptions} ({left} left)
                              {p.validUntil ? ` · until ${day(p.validUntil)}` : ""}
                              {p.lockedToEmail ? " · for one e-mail" : p.lockedToBusiness ? " · for one business" : ""}
                              {p.note ? ` · ${p.note}` : ""}
                            </small>
                          </div>
                          <div className="sc-rowtags">
                            <Link className="sc-btn" href={`/staff/promo-codes/${p.code}${keep}`} prefetch={false}>Who used it</Link>
                            {write ? (
                              <form action={promoStatusAction} className="sc-inline-form">
                                <input type="hidden" name="code" value={p.code} />
                                <input type="hidden" name="keep" value={keep} />
                                <input type="hidden" name="status" value={p.status === "active" ? "paused" : "active"} />
                                <input className="sc-input sc-reason-mini" name="reason" required minLength={3} maxLength={300} placeholder="Reason" aria-label={`Reason to ${p.status === "active" ? "pause" : "resume"} ${p.code}`} />
                                <button className="sc-btn" type="submit">{p.status === "active" ? "Pause" : "Resume"}</button>
                              </form>
                            ) : null}
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                );
              })()}
            </section>

            {write ? (
              <section className="sc-card sc-pad" aria-label="Make a code" data-part="promo-create">
                <h2 className="sc-h2">Make a code</h2>
                <form action={createPromoAction} className="sc-form">
                  <input type="hidden" name="keep" value={keep} />
                  <label className="sc-launch-label" htmlFor="promo-code">Code (4 to 20 letters or digits; leave empty for a random one)</label>
                  <input id="promo-code" name="code" className="sc-input" maxLength={20} pattern="[A-Za-z0-9 ]{4,24}" autoComplete="off" spellCheck={false} />
                  <label className="sc-launch-label" htmlFor="promo-credit">Free credit in rupees (₹1 to ₹50,000)</label>
                  <input id="promo-credit" name="credit" className="sc-input" inputMode="numeric" required pattern="[0-9]{1,5}" />
                  <label className="sc-launch-label" htmlFor="promo-max">How many businesses can use it</label>
                  <input id="promo-max" name="max" className="sc-input" inputMode="numeric" required defaultValue="1" pattern="[0-9]{1,7}" />
                  <label className="sc-launch-label" htmlFor="promo-until">Last day it works (optional)</label>
                  <input id="promo-until" name="until" type="date" className="sc-input" />
                  <label className="sc-launch-label" htmlFor="promo-days">The credit lasts this many days (optional; empty = never ends)</label>
                  <input id="promo-days" name="days" className="sc-input" inputMode="numeric" pattern="[0-9]{1,4}" />
                  <label className="sc-launch-label" htmlFor="promo-email">Only for this e-mail (optional)</label>
                  <input id="promo-email" name="email" type="email" className="sc-input" autoComplete="off" />
                  <label className="sc-launch-label" htmlFor="promo-note">Note: who it is for, why (3 to 300 characters; for the audit log)</label>
                  <input id="promo-note" name="note" className="sc-input" required minLength={3} maxLength={300} />
                  <button className="sc-btn sc-primary" type="submit" data-part="promo-make">Make the code</button>
                </form>
              </section>
            ) : (
              <p className="sc-note" data-part="promo-read-only">Finance reads the codes; owner and support make and pause them.</p>
            )}
          </>
        )}
      </div>
    </>
  );
}
