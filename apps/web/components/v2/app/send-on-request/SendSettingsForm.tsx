"use client";

import Link from "next/link";
import { useState } from "react";

import type { SendReply } from "@/app/app/tenants/[tenantId]/integrations/whatsapp/send-on-request/actions";
import { DAILY_LIMIT, ON_CALL_SAMPLES, SEND_TYPES, type SendPatch, type SendSettings } from "@/lib/api/send-on-request";

import { Tick } from "../ds/Tick";
import { SelectField } from "../settings/simple/fields";
import { alertBox, fieldHelp, okBox } from "../ui";
import { makeT, type Words } from "../words";

/** One switch for each thing that can be sent, with one plain line each, and the most sends a day to one customer. Saved at once; only the Owner changes it. What shows is what the API answered. */
export function SendSettingsForm({ words, initial, canChange, save, base }: { words: Words; initial: SendSettings; canChange: boolean; save?: (patch: SendPatch) => Promise<SendReply>; /** the workspace address (`/app/tenants/<id>`), for the links that say where a block is fixed */ base?: string }) {
  const t = makeT(words);
  const [s, setS] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null);
  async function change(patch: SendPatch) {
    if (!save) return;
    setBusy(true);
    setSaid(null);
    const r = await save(patch).catch(() => ({ ok: false, error: "down" }) as const);
    if (r.ok) {
      setS(r.data);
      setSaid({ ok: true, text: t("so.saved") });
    } else setSaid({ ok: false, text: t(`so.err.${r.error}`) });
    setBusy(false);
  }
  const off = busy || !canChange || !save;
  return (
    <div className="flex flex-col gap-3" data-part="send-settings">
      {SEND_TYPES.map((k) => (
        <div key={k} data-send-type={k}>
          <Tick label={t(`so.type.${k}`)} sub={t(`so.type.${k}.line`)} checked={s.types[k]} disabled={off} onChange={(e) => void change({ types: { [k]: e.target.checked } })} />
        </div>
      ))}
      <SelectField label={t("so.limit")} hint={t("so.limit.help")} value={String(s.dailyLimit)} disabled={off} options={Array.from({ length: DAILY_LIMIT.max }, (_, i) => ({ value: String(i + 1), label: String(i + 1) }))} onChange={(v) => void change({ dailyLimit: Number(v) })} />
      {s.onCall ? (
        <fieldset data-part="on-call" className="m-0 flex min-w-0 flex-col gap-1 border-0 p-0">
          <legend className="mb-1 text-[15px] font-semibold text-ink">{t("sor.call.q")}</legend>
          {ON_CALL_SAMPLES.slice().reverse().map((v) => (
            <label key={v} className="flex min-h-11 items-center gap-3 text-[15px] text-ink">
              <input type="radio" name="on-call-samples" value={v} checked={s.onCall?.samples === v} disabled={off} onChange={() => void change({ onCall: { samples: v } })} className="size-5 shrink-0 accent-ink" />
              {t(`sor.call.${v}`)}
            </label>
          ))}
          {s.onCall.blockedBy ? (
            <p data-part="on-call-blocked" className={`${fieldHelp} m-0`}>
              {t(`sor.call.blocked.${s.onCall.blockedBy}`)}{" "}
              {base && s.onCall.blockedBy !== "first_message_not_approved" ? (
                <Link href={s.onCall.blockedBy === "whatsapp_not_connected" ? `${base}/integrations/whatsapp` : `${base}/settings/all?from=assistant&section=agent`} prefetch={false} className="font-semibold text-brand-text underline underline-offset-4">
                  {t(s.onCall.blockedBy === "whatsapp_not_connected" ? "sor.call.fix.connect" : "sor.call.fix.auto")}
                </Link>
              ) : null}
            </p>
          ) : null}
        </fieldset>
      ) : null}
      {canChange ? null : <p className={fieldHelp}>{t("so.owner_only")}</p>}
      {said ? (
        <p role={said.ok ? "status" : "alert"} className={`${said.ok ? okBox : alertBox} m-0`}>
          {said.text}
        </p>
      ) : null}
    </div>
  );
}
