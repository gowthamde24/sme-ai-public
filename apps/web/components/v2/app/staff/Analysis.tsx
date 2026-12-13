import Link from "next/link";

import { type Count, type Funnel, type Health, type HealthRow, PERIODS, type Period, type Signups, type SupportNumbers, type Usage } from "@/lib/staff/analysis";
import { ANALYSIS } from "@/lib/staff/analysis-words";

/**
 * The analysis pages' bodies (work order item 3): server markup only, no script. Phone first: tiles that wrap, one bar chart per page drawn with plain boxes (the numbers are in a table under "Show the numbers", so nothing lives only in
 * a picture), lists instead of wide tables. Numbers only: no phone number, e-mail address, message words or call audio is ever shown here.
 */
const rupees = (paise: number) => `${paise < 0 ? "−" : ""}₹${Math.round(Math.abs(paise) / 100).toLocaleString("en-IN")}`;
const paiseText = (paise: number) => `${paise < 0 ? "−" : ""}₹${(Math.abs(paise) / 100).toFixed(2)}`;
const shortDay = (d: string) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const pct = (part: number, whole: number) => (whole > 0 ? `${Math.round((part / whole) * 100)}%` : "–");

/** The period chips (7, 30, 90 days); `keep` = the mock's `role=…` to carry along. */
export function PeriodChips({ base, period, keep }: { base: string; period: Period; keep: string }) {
  const role = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  return (
    <nav className="sc-chips" aria-label={ANALYSIS.periodLabel} data-part="period">
      {PERIODS.map((p) => {
        const q = new URLSearchParams({ period: p.key, ...(role ? { role } : {}) });
        return (
          <Link key={p.key} className="sc-chip" href={`${base}?${q.toString()}`} aria-current={p.key === period.key ? "true" : undefined} prefetch={false}>
            {p.label}
          </Link>
        );
      })}
      <span className="sc-mut sc-range">
        {shortDay(period.from)} – {shortDay(period.to)}
      </span>
    </nav>
  );
}

function Tile({ label, value, note, part }: { label: string; value: string; note?: string; part?: string }) {
  return (
    <div className="sc-kp" data-part={part}>
      <span>{label}</span>
      <b>{value}</b>
      {note ? <small className="sc-dim">{note}</small> : null}
    </div>
  );
}

/** One bar per day; the tallest is full height. Decorative: the same numbers are in the table below it. */
function DayBars({ title, rows, unit, part }: { title: string; rows: { day: string; value: number; second?: number }[]; unit: string; part: string }) {
  const top = Math.max(1, ...rows.map((r) => Math.max(r.value, r.second ?? 0)));
  return (
    <section className="sc-card sc-pad sc-chart" aria-label={title} data-part={part}>
      <h2 className="sc-h2">{title}</h2>
      <div className="sc-bars" aria-hidden="true" style={{ gridTemplateColumns: `repeat(${rows.length}, minmax(0, 1fr))` }}>
        {rows.map((r) => (
          <span key={r.day} className="sc-bar" title={`${shortDay(r.day)}: ${r.value} ${unit}`}>
            <i style={{ height: `${Math.round((r.value / top) * 100)}%` }} />
            {r.second !== undefined ? <i className="sc-bar2" style={{ height: `${Math.round((r.second / top) * 100)}%` }} /> : null}
          </span>
        ))}
      </div>
      <p className="sc-bars-axis sc-mut" aria-hidden="true">
        <span>{rows[0] ? shortDay(rows[0].day) : ""}</span>
        <span>{rows.length > 0 ? shortDay(rows[rows.length - 1]!.day) : ""}</span>
      </p>
      <details className="sc-numbers">
        <summary>{ANALYSIS.showNumbers}</summary>
        <div className="sc-scroll">
          <table className="sc-table">
            <thead>
              <tr>
                <th>{ANALYSIS.colDay}</th>
                <th>{unit}</th>
                {rows.some((r) => r.second !== undefined) ? <th>{ANALYSIS.colSecond}</th> : null}
              </tr>
            </thead>
            <tbody>
              {[...rows].reverse().map((r) => (
                <tr key={r.day}>
                  <td data-label={ANALYSIS.colDay}>{shortDay(r.day)}</td>
                  <td data-label={unit}>{r.value}</td>
                  {r.second !== undefined ? <td data-label={ANALYSIS.colSecond}>{r.second}</td> : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}

/** A short list of counts with a bar each (language, business type, source). */
function Shares({ title, counts, names, part }: { title: string; counts: Count[]; names?: Record<string, string>; part: string }) {
  const total = counts.reduce((s, c) => s + c.count, 0);
  return (
    <section className="sc-card sc-pad" aria-label={title} data-part={part}>
      <h2 className="sc-h2">{title}</h2>
      {counts.length === 0 ? (
        <p className="sc-mut sc-quiet">{part === "by-source" ? ANALYSIS.noSource : ANALYSIS.none}</p>
      ) : (
        <ul className="sc-shares">
          {counts.map((c) => (
            <li key={c.key} data-key={c.key}>
              <span>{names?.[c.key] ?? c.key}</span>
              <b>{c.count}</b>
              <i aria-hidden="true" style={{ width: total > 0 ? `${Math.round((c.count / total) * 100)}%` : "0%" }} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function SignupsView({ data, csvHref, rows = true }: { data: Signups; csvHref: string | null; /** a viewer: counts only (C1) */ rows?: boolean }) {
  return (
    <div className="sc-analysis" data-part="signups">
      <div className="sc-kps sc-tiles">
        <Tile label={ANALYSIS.signupsTotal} value={String(data.total)} part="total" />
        <Tile label={ANALYSIS.reached} value={String(data.reached.yes)} note={`${pct(data.reached.yes, data.total)} · ${data.reached.unknown} ${ANALYSIS.notYet}`} part="reached" />
        <Tile label={ANALYSIS.setUp} value={String(data.setUp.yes)} note={pct(data.setUp.yes, data.total)} part="set-up" />
        <Tile label={ANALYSIS.adTick} value={String(data.adTick.yes)} note={pct(data.adTick.yes, data.total)} part="ad-tick" />
      </div>
      <DayBars title={ANALYSIS.signupsPerDay} rows={data.days.map((d) => ({ day: d.day, value: d.count }))} unit={ANALYSIS.unitSignups} part="signups-days" />
      <div className="sc-g3">
        <Shares title={ANALYSIS.byLanguage} counts={data.byLanguage} names={ANALYSIS.languages} part="by-language" />
        <Shares title={ANALYSIS.byType} counts={data.byBusinessType} names={ANALYSIS.types} part="by-type" />
        <Shares title={ANALYSIS.bySource} counts={data.bySource} part="by-source" />
      </div>
      {rows ? (
      <section className="sc-card sc-pad" aria-label={ANALYSIS.latest} data-part="signup-rows">
        <div className="sc-cardhead">
          <h2 className="sc-h2">{ANALYSIS.latest}</h2>
          {csvHref ? (
            <a className="sc-btn" href={csvHref} data-part="csv" download>
              {ANALYSIS.csv}
            </a>
          ) : null}
        </div>
        <p className="sc-note">{ANALYSIS.noContact}</p>
        {data.items.length === 0 ? (
          <p className="sc-empty">{ANALYSIS.none}</p>
        ) : (
          <ul className="sc-rows">
            {data.items.map((r) => (
              <li key={r.id} data-id={r.id}>
                <div>
                  <b>{r.name ?? ANALYSIS.types[r.businessType] ?? r.businessType}</b>
                  <small className="sc-mut">
                    {[r.name ? (ANALYSIS.types[r.businessType] ?? r.businessType) : null, r.town || null, ANALYSIS.languages[r.language] ?? r.language].filter(Boolean).join(" · ")}
                  </small>
                </div>
                <div className="sc-rowtags">
                  <span className={`sc-pill ${r.reached ? "ok" : ""}`}>{r.reached === null ? ANALYSIS.tagNew : r.reached ? ANALYSIS.tagReached : ANALYSIS.tagNotReached}</span>
                  {r.setUp ? <span className="sc-pill ok">{ANALYSIS.tagSetUp}</span> : null}
                  {r.adTick ? <span className="sc-pill">{ANALYSIS.tagAd}</span> : null}
                  <time className="sc-mut" dateTime={r.at}>
                    {new Date(r.at).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" })}
                  </time>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
      ) : null}
    </div>
  );
}

export function FunnelView({ data }: { data: Funnel }) {
  return (
    <div className="sc-analysis" data-part="funnel">
      <p className="sc-note">{ANALYSIS.funnelNote}</p>
      <div className="sc-kps sc-tiles">
        <Tile label={ANALYSIS.signupsTotal} value={String(data.totals.signups)} part="total" />
        <Tile label={ANALYSIS.withTick} value={String(data.totals.withTick)} note={pct(data.totals.withTick, data.totals.signups)} part="with-tick" />
      </div>
      <DayBars title={ANALYSIS.funnelPerDay} rows={data.days.map((d) => ({ day: d.day, value: d.signups, second: d.withTick }))} unit={ANALYSIS.unitSignups} part="funnel-days" />
      <p className="sc-mut sc-legend">
        <i className="sc-key" aria-hidden="true" /> {ANALYSIS.unitSignups} <i className="sc-key sc-key2" aria-hidden="true" /> {ANALYSIS.withTick}
      </p>
    </div>
  );
}

export function UsageView({ data, totalsOnly }: { data: Usage; totalsOnly: boolean }) {
  const minutes = data.byDay ? data.byDay.reduce((s, d) => s + d.minutes, 0) : data.businesses.reduce((s, b) => s + b.minutes, 0);
  const calls = data.byDay ? data.byDay.reduce((s, d) => s + d.calls, 0) : null;
  const providerTotal = data.providers.reduce((s, p) => s + p.costPaise, 0);
  return (
    <div className="sc-analysis" data-part="usage">
      {data.costsRecordedSince ? <p className="sc-note">{ANALYSIS.costsSince(new Date(data.costsRecordedSince).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" }))}</p> : null}
      <div className="sc-kps sc-tiles">
        <Tile label={ANALYSIS.calls} value={calls === null ? "–" : calls.toLocaleString("en-IN")} part="calls" />
        <Tile label={ANALYSIS.minutes} value={Math.round(minutes).toLocaleString("en-IN")} part="minutes" />
        <Tile label={ANALYSIS.spend} value={data.totals.costText} note={`${ANALYSIS.paid} ${data.totals.revenueText}`} part="spend" />
        <Tile label={ANALYSIS.margin} value={data.totals.marginText} note={data.totals.marginPercent === null ? undefined : `${data.totals.marginPercent}%`} part="margin" />
        {data.perMinute ? <Tile label={ANALYSIS.perMinute} value={paiseText(data.perMinute.marginPaise)} note={ANALYSIS.perMinuteNote(paiseText(data.perMinute.ratePaise), paiseText(data.perMinute.costPaise))} part="per-minute" /> : null}
      </div>
      {data.byDay ? <DayBars title={ANALYSIS.minutesPerDay} rows={data.byDay.map((d) => ({ day: d.day, value: Math.round(d.minutes) }))} unit={ANALYSIS.minutes} part="usage-days" /> : null}
      <section className="sc-card sc-pad" aria-label={ANALYSIS.perProvider} data-part="providers">
        <h2 className="sc-h2">{ANALYSIS.perProvider}</h2>
        <ul className="sc-shares">
          {data.providers.map((p) => (
            <li key={p.provider} data-key={p.provider}>
              <span>
                {p.provider} <small className="sc-mut">{p.role}</small>
              </span>
              <b>{p.costText}</b>
              <i aria-hidden="true" style={{ width: providerTotal > 0 ? `${Math.round((p.costPaise / providerTotal) * 100)}%` : "0%" }} />
            </li>
          ))}
        </ul>
      </section>
      {totalsOnly ? null : (
        <section className="sc-card sc-pad" aria-label={ANALYSIS.perBusiness} data-part="per-business">
          <h2 className="sc-h2">{ANALYSIS.perBusiness}</h2>
          <ul className="sc-rows">
            {data.businesses.map((b) => (
              <li key={b.tenantId} data-id={b.tenantId}>
                <div>
                  <b>{b.name}</b>
                  <small className="sc-mut">
                    {b.calls === null ? "" : `${b.calls} ${ANALYSIS.calls.toLowerCase()} · `}
                    {Math.round(b.minutes)} {ANALYSIS.minutes.toLowerCase()}
                    {b.demo ? ` · ${ANALYSIS.demo}` : ""}
                  </small>
                </div>
                <div className="sc-rowtags">
                  <span className="sc-mut">
                    {ANALYSIS.spend} {rupees(b.costPaise)}
                  </span>
                  <span className={`sc-pill ${b.negative ? "bad" : "ok"}`}>
                    {ANALYSIS.margin} {rupees(b.marginPaise)}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function HealthGroup({ title, rows, empty, part, keep, canOpen }: { title: string; rows: HealthRow[]; empty: string; part: string; keep: string; canOpen: boolean }) {
  return (
    <section className="sc-card sc-pad" aria-label={title} data-part={part}>
      <h2 className="sc-h2">
        {title} <span className={`sc-pill ${rows.length > 0 ? "warn" : "ok"}`}>{rows.length}</span>
      </h2>
      {rows.length === 0 ? (
        <p className="sc-mut sc-quiet">{empty}</p>
      ) : (
        <ul className="sc-rows">
          {rows.map((r) => (
            <li key={`${part}-${r.tenantId}`} data-id={r.tenantId}>
              <div>
                <b>{r.name}</b>
                <small className="sc-mut">{[r.town || null, r.detail].filter(Boolean).join(" · ")}</small>
              </div>
              {canOpen ? (
              <div className="sc-rowtags">
                <Link className="sc-btn" href={`/staff/businesses?q=${encodeURIComponent(r.name)}${keep ? `&${keep.replace(/^\?/, "")}` : ""}`} prefetch={false}>
                  {ANALYSIS.open}
                </Link>
              </div>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function HealthView({ data, keep, canOpen }: { data: Health; keep: string; canOpen: boolean }) {
  const groups = [
    { title: ANALYSIS.quiet, rows: data.quiet, empty: ANALYSIS.quietNone, part: "quiet" },
    { title: ANALYSIS.lowCredit, rows: data.lowCredit, empty: ANALYSIS.lowCreditNone, part: "low-credit" },
    { title: ANALYSIS.paused, rows: data.paused, empty: ANALYSIS.pausedNone, part: "paused" },
    { title: ANALYSIS.failed, rows: data.failedPayments, empty: ANALYSIS.failedNone, part: "failed-payments" },
  ];
  return (
    <div className="sc-analysis" data-part="health">
      <div className="sc-kps sc-tiles">
        {groups.map((g) => (
          <Tile key={g.part} label={g.title} value={String(g.rows.length)} part={`count-${g.part}`} />
        ))}
      </div>
      <div className="sc-g2">
        {groups.map((g) => (
          <HealthGroup key={g.part} {...g} keep={keep} canOpen={canOpen} />
        ))}
      </div>
    </div>
  );
}

export function SupportNumbersView({ data }: { data: SupportNumbers }) {
  const minutes = (m: number) => (m < 90 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`);
  return (
    <div className="sc-analysis" data-part="support-numbers">
      <div className="sc-kps sc-tiles">
        <Tile label={ANALYSIS.open} value={String(data.open)} part="open" />
        <Tile label={ANALYSIS.waiting} value={String(data.waiting)} part="waiting" />
        <Tile label={ANALYSIS.closedPeriod} value={String(data.closed)} part="closed" />
        <Tile label={ANALYSIS.firstReply} value={data.firstReply ? minutes(data.firstReply.median) : "–"} note={data.firstReply ? `${ANALYSIS.p90} ${minutes(data.firstReply.p90)}` : ANALYSIS.noReplies} part="first-reply" />
      </div>
      <DayBars title={ANALYSIS.ticketsPerDay} rows={data.days.map((d) => ({ day: d.day, value: d.opened, second: d.closed }))} unit={ANALYSIS.opened} part="ticket-days" />
      <p className="sc-mut sc-legend">
        <i className="sc-key" aria-hidden="true" /> {ANALYSIS.opened} <i className="sc-key sc-key2" aria-hidden="true" /> {ANALYSIS.closedWord}
      </p>
      <section className="sc-card sc-pad" aria-label={ANALYSIS.perBusinessTickets} data-part="tickets-by-business">
        <h2 className="sc-h2">{ANALYSIS.perBusinessTickets}</h2>
        {data.byBusiness.length === 0 ? (
          <p className="sc-mut sc-quiet">{ANALYSIS.none}</p>
        ) : (
          <ul className="sc-rows">
            {data.byBusiness.map((b) => (
              <li key={b.tenantId} data-id={b.tenantId}>
                <div>
                  <b>{b.name}</b>
                </div>
                <div className="sc-rowtags">
                  <span className="sc-mut">
                    {b.tickets} {b.tickets === 1 ? ANALYSIS.ticketWord : ANALYSIS.ticketsWord}
                  </span>
                  {b.open > 0 ? <span className="sc-pill warn">{b.open} {ANALYSIS.open.toLowerCase()}</span> : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
