import { setupHref } from "@/lib/connectors/setup-help";

import { makeT, type Words } from "../words";

/**
 * "Have us set it up" (owner, 5 Dec 2026): at the bottom of every connector card and guide, one plain link that opens OUR support chat on WhatsApp with one fixed sentence naming the tool (the name comes from a closed list: lib/connectors/setup-help.ts).
 * It opens in its own tab; this system sends nothing, the person presses send in their own WhatsApp. No script.
 */
export function SetUpForMe({ tool, words }: { tool: string; words?: Words }) {
  const t = makeT(words);
  return (
    <p className="m-0" data-part="set-up-for-me">
      <a href={setupHref(tool)} target="_blank" rel="noopener noreferrer" data-tool={tool} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-brand-text underline underline-offset-4">
        {t("crm.setup.help")}{" "}
        <span className="sr-only">({t("crm.setup.note")})</span>
      </a>
    </p>
  );
}
