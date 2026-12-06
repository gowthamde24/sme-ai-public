"use client";

import { makeT, type Words } from "../words";
import type { Phase } from "./sign-in-tab";

/** A failure word from the other tab, said in one plain sentence (the same words as the return line). */
const SENTENCE: Record<string, string> = { denied: "crm.oauth.denied", expired: "crm.oauth.expired", ticket_invalid: "crm.oauth.expired", error: "crm.oauth.error", invalid: "crm.oauth.error" };

/**
 * What the waiting tab says under the Connect button while the sign-in is open in the other tab: a calm waiting line with Cancel; then Connected, or one plain sentence (the tab was closed, it took too long, or the closed word the
 * other tab sent). Nothing here is a link to the provider.
 */
export function SignInStatus({ phase, tool, words, onCancel, tabGone = false }: { phase: Phase; tool: string; words?: Words; onCancel: () => void; /** the other tab's handle reads closed: only a hint, the waiting goes on */ tabGone?: boolean }) {
  const t = makeT(words);
  if (phase.kind === "idle") return null;
  const text =
    phase.kind === "waiting"
      ? t("crm.oauth.waiting")
      : phase.kind === "connected"
        ? t("crm.oauth.done", { tool })
        : phase.kind === "timeout"
            ? t("crm.oauth.timeout")
            : t((SENTENCE[phase.word] ?? (phase.word.startsWith("crm_") ? `crm.fail.${phase.word.slice(4)}` : "crm.oauth.error")) as "crm.oauth.error", { tool });
  return (
    <p role="status" aria-live="polite" data-part="sign-in-status" data-phase={phase.kind} className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px] text-muted">
      <span>{text}</span>
      {phase.kind === "waiting" && tabGone ? <span data-part="tab-gone">{t("crm.oauth.tabclosed")}</span> : null}
      {phase.kind === "waiting" ? (
        <button type="button" onClick={onCancel} className="min-h-11 cursor-pointer bg-transparent px-0 text-[15px] font-semibold text-ink underline underline-offset-4">
          {t("crm.oauth.cancel")}
        </button>
      ) : null}
    </p>
  );
}
