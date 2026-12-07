import Link from "next/link";

import type { Group, Row, RowGroup, Sections, Tool } from "@/lib/connectors/unified";
import { ROW_GROUPS, rowsOf } from "@/lib/connectors/unified";

import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { OauthButton, type StartTool } from "./OauthButton";
import { SetUpForMe, type SetupBox } from "./SetUpForMe";
import { SheetNeedsLook, type SheetFix } from "./SheetNeedsLook";
import { ToolMark } from "./ToolMark";
import { chipText, factOf } from "./tool-text";

/**
 * "Connect your tools" (docs/contracts/connectors-v2.md): ONE list, EACH TOOL ONCE (owner, 7 Dec 2026: "why are there 2?"). The rows are grouped by what the tool IS (CRMs and apps, Google Sheets, Lead sources, Calendar), each row has the tool's own mark and name, one small
 * chip for each job it does ("Leads in: Connected · Last lead 2 minutes ago", "Results out: Not connected": a tool with one job shows one chip) and ONE button: a tool you sign in to has the Connect button that starts the sign-in, every other row opens the tool in the side panel on
 * this same page (`?tool=`), where its whole job is: its steps, its settings, its test and its log. The few most shops start with are shown; every other available tool is under "More tools" in the same box. A tool that is not open is not drawn. No technical words.
 * Server-drawn; only the sign-in button is a client part.
 */
// eslint-disable-next-line react-hooks/purity -- a server-drawn list, made once for each request: the default is the moment it is drawn (the tests pass their own)
export function ConnectList({ words, lang, base, sections, failed, now = Date.now(), start, startCalendar, setup = null, sheetFix = null }: { words?: Words; lang: string; base: string; sections: Sections; failed: readonly Group[]; now?: number; start?: StartTool; /** Google Calendar's own sign-in (a different action from the CRMs') */ startCalendar?: () => ReturnType<StartTool>; /** "Have us set it up" can store a request (the API has it) */ setup?: SetupBox | null; /** the linked Google Sheet that needs a look: its panel with "Check again" */ sheetFix?: SheetFix | null }) {
  const t = makeT(words);
  const rows = rowsOf(sections);
  const nameOf = (tool: Tool): string => (tool.nameKey ? t(`cx.t.${tool.nameKey}`) : (tool.label ?? ""));
  /** where the row's button goes: the panel on this page for a tool with a card or a lead source, else the tool's own page (a calendar, the web address of the developers) */
  const hrefOf = (r: Row): string => {
    const out = r.chips.find((c) => c.kind === "out" && c.tool.type !== undefined);
    const lead = r.chips.find((c) => c.kind === "in" && c.tool.kind !== undefined);
    if ((r.group !== "cal" && (out || lead)) || ["google_calendar", "calendly", "calcom"].includes(r.id)) return `${base}/lead-sources?tool=${r.id}`;
    return `${base}${r.chips[0].tool.href}`;
  };
  const row = (r: Row) => {
    const tools = r.chips.map((c) => c.tool);
    const name = nameOf(tools[0]);
    const anyStopped = tools.some((x) => x.state === "needs_attention");
    const anyOn = tools.some((x) => x.state === "connected");
    const state = anyStopped ? "needs_attention" : anyOn ? "connected" : "not_connected";
    // the sign-in that connects this tool (a CRM, Google Calendar): while it is not connected, or when it needs a fresh sign-in
    const signIn = anyStopped ? tools.find((x) => x.oauth && x.state === "needs_attention") : !anyOn ? tools.find((x) => x.oauth) : undefined;
    const action = anyStopped ? "reconnect" : anyOn ? "change" : tools[0].action;
    // a linked sheet that needs a look has its own panel with "Check again" (the one button): the row keeps its one button
    const fixHere = tools.some((x) => x.id === "sheet" && x.state === "needs_attention") && sheetFix !== null;
    const single = r.chips.length === 1;
    return (
      <li key={r.id} className="border-t border-line first:border-t-0" data-tool={r.id} data-state={state}>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <ToolMark id={r.mark} name={name} />
          <div className="min-w-0 flex-1">
            <p className="m-0 text-base font-semibold text-ink">{name}</p>
            <p className="m-0 mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-sm text-muted" data-part="chips">
              {r.chips.map((c) => {
                const x = chipText(t, c, lang, now);
                return (
                  <span key={`${c.kind}-${c.tool.id}`} data-chip={c.kind} data-state={c.tool.state}>
                    {x.label}:{" "}
                    <span className={`font-bold ${c.tool.state === "connected" ? "text-green-text" : c.tool.state === "needs_attention" ? "text-amber-text" : "text-muted"}`}>{x.value}</span>
                  </span>
                );
              })}
            </p>
            {single && tools[0].state === "not_connected" ? <p className="m-0 mt-0.5 text-sm text-muted">{factOf(t, tools[0], lang, now)}</p> : null}
            {r.technical ? <SetUpForMe tool={tools[0].id} words={words} box={setup} /> : null}
          </div>
          {signIn && signIn.oauth && words && (signIn.oauth === "google_calendar" ? startCalendar : start) ? (
            <OauthButton tool={signIn.oauth} label={name} again={signIn.state === "needs_attention"} variant={signIn.variants[0]} words={words} start={start} startCalendar={startCalendar} />
          ) : (
            <Link href={hrefOf(r)} aria-label={`${t(`cx.act.${action}`)}: ${name}`} className={`${action === "reconnect" ? btnMain : btnQuiet} !min-h-10 shrink-0 whitespace-nowrap px-3.5 text-sm font-bold`}>
              {t(`cx.act.${action}`)}
            </Link>
          )}
        </div>
        {fixHere && sheetFix ? <SheetNeedsLook fix={sheetFix} words={words} /> : null}
      </li>
    );
  };
  const box = (g: RowGroup) => {
    const mine = rows.filter((r) => r.group === g && !r.technical);
    if (mine.length === 0) return null;
    const main = mine.filter((r) => !r.more);
    const more = mine.filter((r) => r.more);
    return (
      <section key={g} aria-labelledby={`cx-${g}`} className="mt-6 first:mt-0" data-group={g}>
        <p id={`cx-${g}`} role="heading" aria-level={2} className="m-0 mb-2 text-xs font-bold uppercase tracking-[0.07em] text-muted">
          {t(`cx.grp.${g}`)}
        </p>
        <div className="rounded-xl border border-line bg-surface">
          {main.length > 0 ? <ul className="m-0 list-none p-0">{main.map(row)}</ul> : null}
          {more.length > 0 ? (
            <details className={main.length > 0 ? "border-t border-line" : ""} data-part="more-tools" open={more.some((r) => r.chips.some((c) => c.tool.state === "needs_attention"))}>
              <summary className="flex min-h-11 cursor-pointer items-center px-3.5 text-sm font-bold text-muted">{t("cx.more")}</summary>
              <ul className="m-0 list-none border-t border-line p-0">{more.map(row)}</ul>
            </details>
          ) : null}
        </div>
      </section>
    );
  };
  const technical = rows.filter((r) => r.technical);
  return (
    <div className="mt-6 max-w-[760px]" data-part="connect-list">
      {rows.length === 0 ? <p className="m-0 text-base text-muted">{t("cx.empty")}</p> : null}
      {ROW_GROUPS.map(box)}
      {technical.length > 0 ? (
        <details className="mt-6 rounded-xl border border-line bg-surface" data-part="technical" open={technical.some((r) => r.chips.some((c) => c.tool.state === "needs_attention"))}>
          <summary className="flex min-h-11 cursor-pointer items-center px-3.5 text-sm font-bold text-muted">{t("cx.tech.title")}</summary>
          <p className="m-0 border-t border-line px-3.5 py-2.5 text-[15px] text-muted">{t("cx.tech.note")}</p>
          <ul className="m-0 list-none border-t border-line p-0">{technical.map(row)}</ul>
        </details>
      ) : null}
      {failed.length > 0 ? <p role="status" className="mt-6 text-sm text-muted">{t("cx.load.failed")}</p> : null}
    </div>
  );
}
