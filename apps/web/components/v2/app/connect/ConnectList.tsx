import Link from "next/link";

import type { Group, Row, Sections, Tool } from "@/lib/connectors/unified";
import { rowPlace, rowsOf, rowState } from "@/lib/connectors/unified";

import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { OauthButton, type StartTool } from "./OauthButton";
import { SetUpForMe, type SetupBox } from "./SetUpForMe";
import { SheetNeedsLook, type SheetFix } from "./SheetNeedsLook";
import { ToolMark } from "./ToolMark";
import { chipText, factOf } from "./tool-text";

/**
 * "Connect your tools" (docs/contracts/connectors-v2.md): ONE list, EACH TOOL ONCE (owner, 7 Dec 2026: "why are there 2?"). In the owner's order (23 Dec 2026: WhatsApp, the website form,
 * Google Sheet, the CRMs, then the rest). A tool that is not connected says what it does in one plain line and has "Connect": no status words. A connected, paused or broken one shows one small chip for each job that is on
 * ("Customers come in: Connected · Last lead 2 minutes ago") and is always in the open list, never in a fold. The Facebook lead ads row keeps its earlier look while Meta reviews the app. Each row has ONE button: a tool you sign in to has the Connect button that starts the sign-in, every other row opens the tool in the side panel on
 * this same page (`?tool=`), where its whole job is: its steps, its settings, its test and its log. The few most shops start with are shown; every other available tool is under the ONE "More tools" fold, which names a few of them; the Developers page is in the technical fold. A tool that is not open is not drawn. No technical words.
 * Server-drawn; only the sign-in button is a client part.
 */
/** How many tools the "More tools" line names. */
const HINT_NAMES = 4;
/** Facebook lead ads: the row stays exactly as it was (Meta is reviewing the app). */
const AS_IT_WAS = "meta";
// eslint-disable-next-line react-hooks/purity -- a server-drawn list, made once for each request: the default is the moment it is drawn (the tests pass their own)
export function ConnectList({ words, lang, base, sections, failed, now = Date.now(), start, startCalendar, setup = null, sheetFix = null, developers = false }: { words?: Words; lang: string; base: string; sections: Sections; failed: readonly Group[]; now?: number; start?: StartTool; /** Google Calendar's own sign-in (a different action from the CRMs') */ startCalendar?: () => ReturnType<StartTool>; /** "Have us set it up" can store a request (the API has it) */ setup?: SetupBox | null; /** the linked Google Sheet that needs a look: its panel with "Check again" */ sheetFix?: SheetFix | null; /** the Developers screens are on: their page has a row in the technical fold */ developers?: boolean }) {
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
    const state = rowState(r);
    const anyStopped = state === "needs_attention";
    const anyOn = tools.some((x) => x.state === "connected");
    // the sign-in that connects this tool (a CRM, Google Calendar): while it is not connected, or when it needs a fresh sign-in
    const signIn = anyStopped ? tools.find((x) => x.oauth && x.state === "needs_attention") : !anyOn ? tools.find((x) => x.oauth) : undefined;
    const action = anyStopped ? "reconnect" : anyOn ? "change" : tools[0].action;
    // a linked sheet that needs a look has its own panel with "Check again" (the one button): the row keeps its one button
    const fixHere = tools.some((x) => x.id === "sheet" && x.state === "needs_attention") && sheetFix !== null;
    const chips = r.id === AS_IT_WAS ? r.chips : r.chips.filter((c) => c.tool.state !== "not_connected");
    const does = tools.length === 1 ? factOf(t, tools[0], lang, now) : t(r.group === "sheets" ? "cx.f.sheet.both" : "cx.f.crm.both");
    return (
      <li key={r.id} className="border-t border-line first:border-t-0" data-tool={r.id} data-state={state}>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <ToolMark id={r.mark} name={name} />
          <div className="min-w-0 flex-1">
            <p className="m-0 text-base font-semibold text-ink">{name}</p>
            {chips.length > 0 ? (
              <p className="m-0 mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-sm text-muted" data-part="chips">
                {chips.map((c) => {
                  const x = chipText(t, c, lang, now);
                  return (
                    <span key={`${c.kind}-${c.tool.id}`} data-chip={c.kind} data-state={c.tool.state}>
                      {x.label}:{" "}
                      <span className={`font-bold ${c.tool.state === "connected" ? "text-green-text" : c.tool.state === "needs_attention" ? "text-amber-text" : "text-muted"}`}>{x.value}</span>
                    </span>
                  );
                })}
              </p>
            ) : null}
            {state === "not_connected" ? <p className="m-0 mt-0.5 text-sm text-muted" data-part="does">{does}</p> : null}
            {r.technical ? <SetUpForMe tool={tools[0].id} words={words} box={setup} /> : null}
          </div>
          {signIn && signIn.oauth && words && (signIn.oauth === "google_calendar" ? startCalendar : start) ? (
            <OauthButton tool={signIn.oauth} label={name} again={signIn.state === "needs_attention"} variant={signIn.variants[0]} words={words} start={start} startCalendar={startCalendar} />
          ) : (
            <Link href={hrefOf(r)} aria-label={`${t(`cx.act.${action}`)}: ${name}`} className={`${action === "reconnect" ? btnMain : btnQuiet} !min-h-11 shrink-0 whitespace-nowrap px-3.5 text-sm font-bold`}>
              {t(`cx.act.${action}`)}
            </Link>
          )}
        </div>
        {fixHere && sheetFix ? <SheetNeedsLook fix={sheetFix} words={words} /> : null}
      </li>
    );
  };
  const at = (place: ReturnType<typeof rowPlace>) => rows.filter((r) => rowPlace(r) === place);
  const main = at("main");
  const more = at("more");
  const technical = at("technical");
  const names = more.slice(0, HINT_NAMES).map((r) => nameOf(r.chips[0].tool)).join(", ");
  const fold = "rounded-xl border border-line bg-surface";
  return (
    <div className="mt-6 flex max-w-[760px] flex-col gap-4" data-part="connect-list">
      {rows.length === 0 ? <p className="m-0 text-base text-muted">{t("cx.empty")}</p> : null}
      {main.length > 0 ? (
        <ul aria-label={t("cx.title")} data-part="main-tools" className={`m-0 list-none p-0 ${fold}`}>
          {main.map(row)}
        </ul>
      ) : null}
      {more.length > 0 ? (
        <details className={fold} data-part="more-tools">
          <summary className="min-h-11 cursor-pointer px-3.5 py-3 text-base font-semibold text-ink">
            {t("cx.more")}
            <span className="block text-sm font-normal text-muted" data-part="more-hint">
              {more.length > HINT_NAMES ? t("cx.more.hint", { names }) : names}
            </span>
          </summary>
          <ul className="m-0 list-none border-t border-line p-0">{more.map(row)}</ul>
        </details>
      ) : null}
      {technical.length > 0 || developers ? (
        <details className={fold} data-part="technical">
          <summary className="min-h-11 cursor-pointer px-3.5 py-3 text-sm font-bold text-muted">{t("cx.tech.title")}</summary>
          <p className="m-0 border-t border-line px-3.5 py-2.5 text-[15px] text-muted">{t("cx.tech.note")}</p>
          <ul className="m-0 list-none border-t border-line p-0">
            {technical.map(row)}
            {developers ? (
              <li className="flex items-center gap-3 border-t border-line px-3.5 py-3 first:border-t-0" data-tool="developers">
                <div className="min-w-0 flex-1">
                  <p className="m-0 text-base font-semibold text-ink">{t("sg.row.developers")}</p>
                  <p className="m-0 mt-0.5 text-sm text-muted">{t("sg.row.developers.d")}</p>
                </div>
                <Link href={`${base}/developers`} aria-label={`${t("sg.v.open")}: ${t("sg.row.developers")}`} className={`${btnQuiet} !min-h-11 shrink-0 whitespace-nowrap px-3.5 text-sm font-bold`}>
                  {t("sg.v.open")}
                </Link>
              </li>
            ) : null}
          </ul>
        </details>
      ) : null}
      {failed.length > 0 ? <p role="status" className="m-0 text-sm text-muted">{t("cx.load.failed")}</p> : null}
    </div>
  );
}
