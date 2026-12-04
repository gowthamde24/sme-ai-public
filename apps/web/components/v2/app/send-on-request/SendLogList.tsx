import Link from "next/link";

import type { SendLog } from "@/lib/api/send-on-request";

import { indiaClock, indiaDay } from "../today/time";
import { link, mutedText, pillAmber, pillGreen, pillInfo, pillNeutral, surfaceFlat } from "../ui";
import { dayShort } from "../visits/dates";
import type { Say } from "../words";

const TONE = { sent: pillGreen, queued: pillInfo, waiting_for_window: pillInfo, asked_you: pillAmber, not_sent: pillNeutral } as const;

/** Who asked, what, what happened and why not. Server markup. A thing held for the owner opens the chat where its draft waits. */
export function SendLogList({ log, base, lang, t, cursor, path }: { log: SendLog; base: string; lang: string; t: Say; cursor: string | null; path: string }) {
  if (log.items.length === 0 && !cursor) return <p className={mutedText}>{t("so.log.empty")}</p>;
  return (
    <>
      <ul data-part="send-log" className="mt-3 flex list-none flex-col gap-3 p-0">
        {log.items.map((r) => (
          <li key={r.id} className={surfaceFlat} data-outcome={r.outcome}>
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <Link prefetch={false} href={`${base}/leads/${r.leadId}`} className={`${link} [overflow-wrap:anywhere]`}>
                {r.name ?? t("so.noname")}
              </Link>
              <time dateTime={r.at} className="text-sm text-muted">{`${dayShort(indiaDay(r.at), lang)}, ${indiaClock(r.at)}`}</time>
            </div>
            <p className="m-0 text-base [overflow-wrap:anywhere]">{[t(`so.type.${r.type}`), r.what.join(", ")].filter(Boolean).join(": ")}</p>
            <p className="m-0 mt-2 flex flex-wrap items-center gap-2 text-sm">
              <span className={TONE[r.outcome]}>{t(`so.outcome.${r.outcome}`)}</span>
              {r.reason ? <span>{t(`so.reason.${r.reason}`)}</span> : null}
            </p>
            {r.outcome === "asked_you" ? (
              <Link prefetch={false} href={`${base}/chats/${r.leadId}`} className={link}>
                {t("so.open_draft")}
              </Link>
            ) : null}
          </li>
        ))}
      </ul>
      <p className="mt-3 flex flex-wrap gap-4">
        {cursor ? <Link prefetch={false} href={path} className={link}>{t("so.first_page")}</Link> : null}
        {log.nextCursor ? <Link prefetch={false} href={`${path}?${new URLSearchParams({ cursor: log.nextCursor })}`} className={link}>{t("so.more")}</Link> : null}
      </p>
    </>
  );
}
