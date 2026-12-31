import { NameCheckDone } from "@/components/v2/app/campaigns/name-check";
import { mentionsChildName } from "@/components/v2/app/campaigns/info-rules";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";

import { studentFirstNames } from "../../child-names";

/**
 * "Is this about one child?" (a warning, never a refusal), as its own part of the check page: it reads the students page by page, which can take a moment in a big school, so the page is shown FIRST and this note streams in when it is ready (behind a Suspense). A whole word of the saved message that is a first name of the students it goes to (the class or section by id, or the whole school); when the school is bigger than the check reads, or a page could not be read, it says the check was not complete. SERVER ONLY. While it reads, the page says "We are still checking the names…" and holds Send (at most 8 seconds).
 */
export async function NameNote({ accessToken, tenantId, scope, text }: { accessToken: string; tenantId: string; scope: { programmeId?: string; groupId?: string }; text: string }) {
  const t = appT(await getLang());
  const found = await studentFirstNames(accessToken, tenantId, scope);
  const warn = mentionsChildName(text, found.names);
  // (always ends with NameCheckDone: the page holds Send until this has an answer)
  return (
    <>
      {warn ? <p role="note" data-part="name-warning" className="rounded-lg border border-amber-text p-3 text-base">{t("msf.c.name.warn")}</p> : null}
      {!warn && !found.complete ? <p role="note" data-part="name-partial" className="rounded-lg border border-line bg-surface-2 p-3 text-base">{t("msf.c.name.partial")}</p> : null}
      <NameCheckDone />
    </>
  );
}
