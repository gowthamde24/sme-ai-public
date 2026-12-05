import Link from "next/link";

import { whenWords } from "@/lib/connectors/when";
import type { Group, Sections, Tool } from "@/lib/connectors/unified";

import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { OauthButton, type StartTool } from "./OauthButton";
import { ToolMark } from "./ToolMark";

const GROUP_KEY: Record<Group, string> = { in: "cx.g.in", out: "cx.g.out", cal: "cx.g.cal" };

/**
 * "Connect your tools" (docs/contracts/connectors-v2.md), the start list, as the owner asked on 5 Dec 2026: "as simple as possible". Three boxed lists by what the shop wants (Get leads from, Send results to, Calendar). ONE row for
 * each tool: its own mark, its name, its state in one phrase (Connected, Not connected, Needs a look) with ONE line of facts, and ONE button (a tool you sign in to has a Connect button that starts the sign-in; the others open their
 * steps). The few most shops start with are shown; every other available tool is under "More tools" in the same box. A tool that is not open is not drawn. No technical words. Server-drawn; only the sign-in button is a script.
 */
// eslint-disable-next-line react-hooks/purity -- a server-drawn list, made once for each request: the default is the moment it is drawn (the tests pass their own)
export function ConnectList({ words, lang, base, sections, failed, now = Date.now(), start }: { words?: Words; lang: string; base: string; sections: Sections; failed: readonly Group[]; now?: number; start?: StartTool }) {
  const t = makeT(words);
  const nameOf = (tool: Tool): string => (tool.nameKey ? t(`cx.t.${tool.nameKey}`) : (tool.label ?? ""));
  const fact = (tool: Tool): string => {
    if (tool.state === "needs_attention") return tool.problemText ?? t(`cx.r.${tool.reason ?? "other"}`);
    if (tool.state === "connected") {
      if (tool.received7d !== null) return tool.lastAt ? t("cx.f.last", { when: whenWords(tool.lastAt, lang, now), n: tool.received7d }) : t("cx.f.noleads");
      return tool.group === "out" ? t("cx.f.out.on") : t(`cx.f.${tool.factKey}`); // a calendar says what it does, not "Connected" a second time
    }
    return t(`cx.f.${tool.factKey}`);
  };
  const row = (tool: Tool) => {
    const name = nameOf(tool);
    const word = tool.state === "connected" ? t("cx.st.working") : tool.state === "needs_attention" ? t("cx.st.stopped") : t("cx.st.none");
    return (
      <li key={tool.id} className="flex items-center gap-3 border-t border-line px-3.5 py-3 first:border-t-0" data-tool={tool.id} data-state={tool.state}>
        <ToolMark id={tool.mark} name={name} />
        <div className="min-w-0 flex-1">
          <p className="m-0 text-base font-semibold text-ink">{name}</p>
          <p className="m-0 mt-0.5 text-sm text-muted">
            <span className={`font-bold ${tool.state === "connected" ? "text-green-text" : tool.state === "needs_attention" ? "text-amber-text" : "text-muted"}`}>{word}</span>
            {" · "}
            {fact(tool)}
          </p>
        </div>
        {tool.oauth && start && words ? (
          <OauthButton tool={tool.oauth} label={name} again={tool.state === "needs_attention"} variant={tool.variants[0]} words={words} start={start} />
        ) : (
          <Link href={`${base}${tool.href}`} aria-label={`${t(`cx.act.${tool.action}`)}: ${name}`} className={`${tool.action === "reconnect" ? btnMain : btnQuiet} !min-h-10 shrink-0 whitespace-nowrap px-3.5 text-sm font-bold`}>
            {t(`cx.act.${tool.action}`)}
          </Link>
        )}
      </li>
    );
  };
  const box = (s: Sections[number]) => {
    const main = s.tools.filter((x) => !x.more);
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
  const left = sections.filter((s) => s.group === "in");
  const right = sections.filter((s) => s.group !== "in");
  return (
    <div className="mt-6 grid max-w-[980px] gap-x-8 gap-y-6 lg:grid-cols-2 lg:items-start" data-part="connect-list">
      {sections.length === 0 ? <p className="m-0 text-base text-muted lg:col-span-2">{t("cx.empty")}</p> : null}
      {left.length > 0 ? <div>{left.map(box)}</div> : null}
      {right.length > 0 ? <div>{right.map(box)}</div> : null}
      {failed.length > 0 ? <p role="status" className="m-0 text-sm text-muted lg:col-span-2">{t("cx.load.failed")}</p> : null}
    </div>
  );
}
