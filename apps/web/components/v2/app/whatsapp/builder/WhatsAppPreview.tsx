import { fillName, type DraftLang, type Message } from "@/lib/templates/meta-checks";

import type { Say } from "../../words";
import { PreviewBubble, PreviewFrame } from "./PreviewFrame";

/**
 * THE LIVE WHATSAPP PREVIEW: what the customer sees, in WhatsApp's own colours (light and dark): the business name on top, one bubble (title in bold, message, small line at the bottom) and each button under it, with a sample first name in place of the name chip.
 * Pure markup (no state): the language switch belongs to the builder.
 */
export function WhatsAppPreview({ message, lang, business, sample, t }: { message: Message; lang: DraftLang; business: string; sample: string; t: Say }) {
  const d = message.drafts[lang];
  const fill = (s: string) => fillName(s, sample);
  return (
    <PreviewFrame lang={lang} business={business} t={t}>
      <PreviewBubble lang={lang}>
        {d.header ? <b className="mb-1 block">{fill(d.header)}</b> : null}
        <p className="m-0 whitespace-pre-wrap [overflow-wrap:anywhere]">{fill(d.body)}</p>
        {d.footer ? <p className="m-0 mt-1.5 text-[12.5px] text-[#54656f] dark:text-[#a9b6be]">{fill(d.footer)}</p> : null}
      </PreviewBubble>
      {d.buttons.map((b) => (
        <span key={b} data-part="wa-button" lang={lang} className="mt-[3px] w-[92%] rounded-[10px] round-ok bg-white px-2.5 py-2 text-center text-[14.5px] font-semibold text-[#0a6c8f] shadow-[0_1px_1px_rgba(0,0,0,.12)] dark:bg-[#202c33] dark:text-[#53bdeb]">
          {fill(b)}
        </span>
      ))}
    </PreviewFrame>
  );
}
