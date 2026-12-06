import { appDict } from "@/i18n/app";
import { LANGS, type Lang } from "@/i18n/lang";

/** The name of the first tab of the Connectors row when CONNECT_V2_SCREENS is on ("Connect your tools", in the person's language): plain data for the frame, not a word of the frame's own dictionary (that one has a size limit). */
export function connectTabWord(lang: string): string {
  const dict = appDict((LANGS as readonly string[]).includes(lang) ? (lang as Lang) : "en") as Record<string, string>;
  return dict["cx.title"] ?? "Connect your tools";
}
