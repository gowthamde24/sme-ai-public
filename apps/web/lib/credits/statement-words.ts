import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import type { Statement } from "@/lib/api/credits";

/** The lines about automatic WhatsApp replies in the person's language, the count filled in; every other line keeps the API's label. SERVER ONLY: worded here, so the statement in the browser stays as small as it was (route JS budget). */
export async function statementInWords(s: Statement): Promise<Statement> {
  if (s.items.every((i) => i.replies === undefined)) return s;
  const t = appT(await getLang());
  return { ...s, items: s.items.map(({ replies: n, ...i }) => (n === undefined ? i : { ...i, label: n === "back" ? t("cr.history.replyBack") : t("cr.history.autoReplies", { n: n.toLocaleString("en-IN") }) })) };
}
