"use client";

import type { CopyInput, CopyStart } from "@/lib/employees/copy";
import type { Done, Employee } from "@/lib/employees/types";

import { makeT } from "../../words";
import { CopyForm } from "../copy/CopyForm";
import { Card, type TabProps } from "./shared";

export type OwnThings = { start: CopyStart | null; save: (input: CopyInput) => Promise<Done<Employee>> };

/** "What it does" of a copy of the main assistant: the only settings that are its own (job, name and voice, what it never says), the form it was made with. Everything else is the shop's. Read only for the others, and when the form's start could not be read. */
export function OwnTab({ emp, words, canEdit, onChange, own, sampleEndpoint }: TabProps & { own: OwnThings; sampleEndpoint: string }) {
  const t = makeT(words);
  if (canEdit && own.start) return <CopyForm start={own.start} words={words} sampleEndpoint={sampleEndpoint} edit={{ employee: emp, save: own.save, onSaved: onChange }} />;
  const never = [...(emp.copy?.rules ?? []).filter((r) => words[`emp.copy.rule.${r}`]).map((r) => t(`emp.copy.rule.${r}`)), ...emp.neverSay];
  return (
    <>
      {canEdit ? (
        <p role="status" className="m-0 text-[15px] text-ink">
          {t("emp.err.unavailable")}
        </p>
      ) : null}
      <Card title={t("emp.copy.job.edit", { name: emp.name })}>
        <p className="m-0 whitespace-pre-line text-base text-ink">{emp.extraInstructions ?? t("emp.copy.job.none")}</p>
      </Card>
      {never.length > 0 ? (
        <Card title={t("emp.copy.never.h")}>
          <ul className="m-0 pl-5 text-base text-ink">
            {never.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Card>
      ) : null}
    </>
  );
}
