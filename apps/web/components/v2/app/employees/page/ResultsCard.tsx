"use client";

import type { EmployeeResults, Period } from "@/lib/api/employee-results";

import { makeT, type Words } from "../../words";
import { Card } from "./shared";

const COLUMNS: readonly Period[] = ["today", "days_7", "days_30"];
const clock = (s: number): string => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/**
 * What this employee's answered calls came to: today, 7 days, 30 days. Only what is counted from stored calls. A number of calls opens "Calls it took" on this page: the one list that is of this employee alone; the other
 * numbers have no such list, so they are not links. "Questions with no answer" is left out when the API does not tell it (its switch is off, or this person may not read them).
 */
export function ResultsCard({ results, words, main, openCalls }: { results: EmployeeResults | "unread"; words: Words; /** the main assistant beside others: it also has the calls with no employee noted */ main: boolean; openCalls: () => void }) {
  const t = makeT(words);
  if (results === "unread")
    return (
      <Card title={t("emp.res.title")}>
        <p data-part="emp-res-unread" className="m-0 text-base text-ink">
          {t("emp.res.unread")}
        </p>
      </Card>
    );
  const at = COLUMNS.map((p) => ({ p, ...results[p] }));
  const rows: { key: string; cells: React.ReactNode[] }[] = [
    {
      key: "calls",
      cells: at.map((r) =>
        r.callsAnswered === 0 ? (
          "0"
        ) : (
          <button key={r.p} type="button" onClick={openCalls} aria-label={t("emp.res.open", { period: t(`emp.res.${r.p}`), n: r.callsAnswered })} className="inline-flex min-h-11 min-w-11 items-center justify-end font-semibold text-brand-text underline underline-offset-2">
            {r.callsAnswered}
          </button>
        ),
      ),
    },
    { key: "visits", cells: at.map((r) => r.visitsBooked) },
    { key: "back", cells: at.map((r) => r.callBacks) },
    ...(at.every((r) => r.notAnswered !== null) ? [{ key: "unknown", cells: at.map((r) => r.notAnswered) }] : []),
    {
      key: "length",
      cells: at.map((r) =>
        r.averageSeconds === null ? (
          <span key={r.p}>
            <span aria-hidden="true">-</span>
            <span className="sr-only">{t("emp.res.length.none")}</span>
          </span>
        ) : (
          clock(r.averageSeconds)
        ),
      ),
    },
  ];
  return (
    <Card title={t("emp.res.title")} desc={main ? `${t("emp.res.d")} ${t("emp.res.d.main")}` : t("emp.res.d")}>
      <table data-part="emp-results" className="w-full border-collapse text-left text-[15px]">
        <thead>
          <tr>
            <th scope="col" className="p-0 pb-1 font-normal">
              <span className="sr-only">{t("emp.res.what")}</span>
            </th>
            {COLUMNS.map((p) => (
              <th key={p} scope="col" className="p-0 pb-1 pl-2 text-right align-bottom text-sm font-semibold text-muted">
                {t(`emp.res.${p}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} data-row={r.key} className="border-t border-line">
              <th scope="row" className="break-words p-0 py-2 font-medium text-ink">
                {t(`emp.res.${r.key}`)}
              </th>
              {r.cells.map((c, i) => (
                <td key={COLUMNS[i]} className="p-0 pl-2 text-right tabular-nums text-ink">
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
