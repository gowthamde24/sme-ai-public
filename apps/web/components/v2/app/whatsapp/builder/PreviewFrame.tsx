import type { ReactNode } from "react";

import type { Say } from "../../words";

/** The phone screen of a WhatsApp preview, in WhatsApp's own colours (light and dark): the business on top, "Today", then what is inside. Pure markup; shared by the message builder and the "New template" form. */
export function PreviewFrame({ lang, business, t, children }: { lang: string; business: string; t: Say; children: ReactNode }) {
  return (
    <div data-part="wa-preview" data-lang={lang} className="mx-auto w-full max-w-[360px] overflow-hidden rounded-[18px] round-ok border border-line bg-[#efeae2] dark:bg-[#0b141a]">
      <div className="flex items-center gap-2.5 bg-[#f0f2f5] px-3 py-2.5 text-[#111b21] dark:bg-[#1f2c34] dark:text-[#e9edef]">
        <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-full bg-brand font-bold text-on-brand">
          {[...business][0] ?? "?"}
        </span>
        <span className="min-w-0">
          <b className="block truncate text-[15px] leading-tight">{business}</b>
          <span className="block text-xs text-[#54656f] dark:text-[#a9b6be]">{t("jobs.tb.s3.account")}</span>
        </span>
      </div>
      <div className="flex flex-col items-start gap-0.5 px-3 pb-4 pt-3.5">
        <span className="mb-2.5 self-center rounded-lg bg-[#f0f2f5] px-2.5 py-0.5 text-[11.5px] text-[#54656f] dark:bg-[#1f2c34] dark:text-[#a9b6be]">{t("jobs.tb.s3.today")}</span>
        {children}
      </div>
    </div>
  );
}

export function PreviewBubble({ lang, children }: { lang: string; children: ReactNode }) {
  return (
    <div lang={lang} data-part="wa-bubble" className="max-w-[92%] rounded-[2px_12px_12px_12px] round-ok bg-white px-2.5 pb-2 pt-2 text-[14.5px] leading-[1.4] text-[#111b21] shadow-[0_1px_1px_rgba(0,0,0,.12)] dark:bg-[#202c33] dark:text-[#e9edef]">
      {children}
    </div>
  );
}
