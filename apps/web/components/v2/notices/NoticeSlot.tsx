import { appDict } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { canHide, noticeText, type Notice } from "@/lib/notices/notices";

import type { NoticeView, NoticeWords } from "./NoticeBar";

/** The bar's words and lines in the person's language (server side: the browser gets only what it shows). */
export function noticeProps(notices: Notice[], lang: Lang): { notices: NoticeView[]; words: NoticeWords } {
  const d = appDict(lang) as Record<string, string>;
  const w = (k: string, fallback: string) => d[k] ?? fallback;
  return {
    notices: notices.map((n) => ({ id: n.id, kind: n.kind, text: noticeText(n, lang), canHide: canHide(n.kind) })),
    words: { kind: { incident: w("notice.kind.incident", "Service problem"), maintenance: w("notice.kind.maintenance", "Planned maintenance"), info: w("notice.kind.info", "Notice") }, hide: w("notice.hide", "Hide") },
  };
}
