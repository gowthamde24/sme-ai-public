"use client";

import Link from "next/link";

import { byVoice, type AnsweredLines, type MoreLines, type PausedBy, type Teammate } from "@/lib/employees/copy";

import { btnQuiet } from "../../ui";
import { makeT, type Words } from "../../words";
import { Card } from "../page/shared";
import { NumbersList, type LineActions } from "./NumbersList";
import { PausedNote } from "./PausedNote";

export type WhoAnswers = { lines: AnsweredLines; team: readonly Teammate[]; actions: LineActions; paused?: PausedBy; more?: MoreLines };

/** "Who answers which number" as a card: on an employee's Phone tab (with the way to one more number). */
export function WhoCard({ who, words, base, canEdit, another = false }: { who: WhoAnswers; words: Words; base: string; canEdit: boolean; another?: boolean }) {
  const t = makeT(words);
  const main = who.team.find((p) => p.isDefault);
  const mainName = main?.name ?? t("emp.default");
  return (
    <Card title={t("emp.copy.who.h")} desc={t(byVoice("emp.copy.who.d", main?.gender), { main: mainName })}>
      <PausedNote by={who.paused} words={words} base={base} />
      {who.lines.lines.length > 0 ? <NumbersList first={who.lines} team={who.team} mainName={mainName} words={words} canEdit={canEdit} actions={who.actions} paused={!!who.paused} more={who.more} /> : <p className="m-0 text-base text-ink">{t("emp.copy.num.none")}</p>}
      {another && canEdit ? (
        <Link href={`${base}/phone-number`} prefetch={false} className={`${btnQuiet} self-start`}>
          {t("emp.copy.num.another")}
        </Link>
      ) : null}
    </Card>
  );
}
