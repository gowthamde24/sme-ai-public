import Link from "next/link";

import { whenWords } from "@/lib/connectors/when";
import type { Group, Sections, Tool } from "@/lib/connectors/unified";

import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { OauthButton, type StartTool } from "./OauthButton";
import { SetUpForMe, type SetupBox } from "./SetUpForMe";
import { SheetNeedsLook, type SheetFix } from "./SheetNeedsLook";
import { ToolMark } from "./ToolMark";

const GROUP_KEY: Record<Group, string> = { in: "cx.g.in", out: "cx.g.out", cal: "cx.g.cal" };

/**
 * "Connect your tools" (docs/contracts/connectors-v2.md), the start list, as the owner asked on 5 Dec 2026: "as simple as possible". Three boxed lists by what the shop wants (Get leads from, Send results to, Calendar). ONE row for
 * each tool: its own mark, its name, its state in one phrase (Connected, Not connected, Needs a look) with ONE line of facts, and ONE button (a tool you sign in to has a Connect button that starts the sign-in; the others open their
 * steps). The few most shops start with are shown; every other available tool is under "More tools" in the same box. A tool that is not open is not drawn. No technical words. Server-drawn; only the sign-in button is a script.
 */
// eslint-disable-next-line react-hooks/purity -- a server-drawn list, made once for each request: the default is the moment it is drawn (the tests pass their own)
export function ConnectList({ words, lang, base, sections, failed, now = Date.now(), start, startCalendar, setup = null, sheetFix = null }: { words?: Words; lang: string; base: string; sections: Sections; failed: readonly Group[]; now?: number; start?: StartTool; /** Google Calendar's own sign-in (a different action from the CRMs') */ startCalendar?: () => ReturnType<StartTool>; /** "Have us set it up" can store a request (the API has it) */ setup?: SetupBox | null; /** the linked Google Sheet that needs a look: its panel with "Check again" */ sheetFix?: SheetFix | null }) {
  const t = makeT(words);
  const nameOf = (tool: Tool): string => (tool.nameKey ? t(`cx.t.${tool.nameKey}`) : (tool.label ?? ""));
  const fact = (tool: Tool): string => {
    if (tool.state === "needs_attention") return tool.problemText ?? t(`cx.r.${tool.reason ?? "other"}`);
    if (tool.state === "connected" && tool.pull) return tool.pull.on ? (tool.pull.lastAt ? t("cx.f.pull.on", { when: whenWords(tool.pull.lastAt, lang, now) }) : t("cx.f.pull.on.never")) : t("cx.f.pull.off");
    if (tool.state === "connected") {
      if (tool.received7d !== null) return tool.lastAt ? t("cx.f.last", { when: whenWords(tool.lastAt, lang, now), n: tool.received7d }) : t("cx.f.noleads");
      return tool.group === "out" ? t("cx.f.out.on") : t(`cx.f.${tool.factKey}`); // a calendar says what it does, not "Connected" a second time
    }
    return t(`cx.f.${tool.factKey}`);
  };
  const row = (tool: Tool) => {
    const name = nameOf(tool);
    const word = tool.state === "connected" ? t("cx.st.working") : tool.state === "needs_attention" ? t("cx.st.stopped") : t("cx.st.none");
    // a linked sheet that needs a look has its own panel with "Check again" (the one button): the row keeps no second one
    const fixHere = tool.id === "sheet" && tool.state === "needs_attention" && sheetFix !== null;
    return (
      <li key={tool.id} className="border-t border-line first:border-t-0" data-tool={tool.id} data-state={tool.state}>
        <div className="flex items-center gap-3 px-3.5 py-3">
          <ToolMark id={tool.mark} name={name} />
          <div className="min-w-0 flex-1">
            <p className="m-0 text-base font-semibold text-ink">
              {name}
              {tool.job ? <span className="font-normal text-muted" data-part="tool-job"> · {t(`cx.job.${tool.job}`)}</span> : null}
            </p>
            <p className="m-0 mt-0.5 text-sm text-muted">
              <span className={`font-bold ${tool.state === "connected" ? "text-green-text" : tool.state === "needs_attention" ? "text-amber-text" : "text-muted"}`}>{word}</span>
              {" · "}
              {fact(tool)}
            </p>
            {tool.technical ? <SetUpForMe tool={tool.id} words={words} box={setup} /> : null}
          </div>
          {fixHere ? null : tool.oauth && words && (tool.oauth === "google_calendar" ? startCalendar : start) ? (
            <OauthButton tool={tool.oauth} label={name} again={tool.state === "needs_attention"} variant={tool.variants[0]} words={words} start={tool.oauth === "google_calendar" ? () => (startCalendar as () => ReturnType<StartTool>)() : (start as StartTool)} />
          ) : (
            <Link href={`${base}${tool.href}`} aria-label={`${t(`cx.act.${tool.action}`)}: ${name}`} className={`${tool.action === "reconnect" ? btnMain : btnQuiet} !min-h-10 shrink-0 whitespace-nowrap px-3.5 text-sm font-bold`}>
              {t(`cx.act.${tool.action}`)}
            </Link>
          )}
        </div>
        {fixHere && sheetFix ? <SheetNeedsLook fix={sheetFix} words={words} /> : null}
      </li>
    );
  };
  const box = (s: Sections[number]) => {
    const main = s.tools.filter((x) => !x.more && !x.technical);
    const more = s.tools.filter((x) => x.more);
    return (
      <section key={s.group} aria-labelledby={`cx-${s.group}`} className="mt-6 first:mt-0" data-group={s.group}>
        <p id={`cx-${s.group}`} role="heading" aria-level={2} className="m-0 mb-2 text-xs font-bold uppercase tracking-[0.07em] text-muted">
          {t(GROUP_KEY[s.group])}
        </p>
        <div className="rounded-xl border border-line bg-surface">
          {main.length > 0 ? <ul className="m-0 list-none p-0">{main.map(row)}</ul> : null}
          {more.length > 0 ? (
            <details className={main.length > 0 ? "border-t border-line" : ""} data-part="more-tools" open={more.some((x) => x.state === "needs_attention")}>
              <summary className="flex min-h-11 cursor-pointer items-center px-3.5 text-sm font-bold text-muted">{t("cx.more")}</summary>
              <ul className="m-0 list-none border-t border-line p-0">{more.map(row)}</ul>
            </details>
          ) : null}
        </div>
      </section>
    );
  };
  const technical = sections.flatMap((s) => s.tools.filter((x) => x.technical));
  const left = sections.filter((s) => s.group === "in");
  const right = sections.filter((s) => s.group !== "in");
  return (
    <div className="mt-6 grid max-w-[980px] gap-x-8 gap-y-6 lg:grid-cols-2 lg:items-start" data-part="connect-list">
      {sections.length === 0 ? <p className="m-0 text-base text-muted lg:col-span-2">{t("cx.empty")}</p> : null}
      {left.length > 0 ? <div>{left.map(box)}</div> : null}
      {right.length > 0 ? <div>{right.map(box)}</div> : null}
      {technical.length > 0 ? (
        <details className="rounded-xl border border-line bg-surface lg:col-span-2" data-part="technical" open={technical.some((x) => x.state === "needs_attention")}>
          <summary className="flex min-h-11 cursor-pointer items-center px-3.5 text-sm font-bold text-muted">{t("cx.tech.title")}</summary>
          <p className="m-0 border-t border-line px-3.5 py-2.5 text-[15px] text-muted">{t("cx.tech.note")}</p>
          <ul className="m-0 list-none border-t border-line p-0">{technical.map(row)}</ul>
        </details>
      ) : null}
      {failed.length > 0 ? <p role="status" className="m-0 text-sm text-muted lg:col-span-2">{t("cx.load.failed")}</p> : null}
    </div>
  );
}
