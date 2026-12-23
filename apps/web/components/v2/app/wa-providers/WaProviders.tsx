"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import type { ProviderError, ProviderReply } from "@/app/app/tenants/[tenantId]/integrations/whatsapp/providers/actions";
import { CONNECTABLE, type Provider, type ProviderRow } from "@/lib/api/wa-providers";
import { ADDRESSES } from "@/lib/site/business";
import { NOT_A_LOGIN, SecretInput } from "@/components/v2/app/ds/secret-input";

import { copyToClipboard } from "../lead-desk/CopyBox";
import { alertBox, btnMain, btnQuiet, fieldHelp, noteBox, okBox } from "../ui";
import { makeT, type Words } from "../words";

export type ProviderActions = {
  connect: (provider: string, body: { apiKey: string; webhookSecret?: string; campaigns?: { template: string; campaignName: string }[] }) => Promise<ProviderReply>;
  test: (provider: string, template: string, language: string) => Promise<ProviderReply>;
  disconnect: (provider: string) => Promise<ProviderReply>;
  checklist: (provider: string, id: string, done: boolean) => Promise<ProviderReply>;
};
/** The test message's languages: the four launch languages only (Tamil and Marathi are paused; owner, 9 Nov 2026). */
const LANGS = ["en", "hi", "te", "kn"] as const;

/**
 * The providers (C1's wa-provider-connectors.md): Interakt and AiSensy can be connected, Wati, Gupshup and others are "Coming soon". We send only approved templates; the provider bills the shop. The key is typed once, sent once and cleared:
 * it is never shown back (only its last four characters come from the API). The owner confirms on the checklist that the provider's own auto-replies are off (two assistants answering one customer is the main risk). A connection is STORED, NOT VERIFIED (C1, 2 Dec): the screen says so, and that sending is not switched on yet. `actions` is absent for an
 * Admin and in the mock: everything is shown and nothing changes.
 */
export function WaProviders({ words, rows, isOwner, actions }: { words: Words; rows: ProviderRow[]; isOwner: boolean; actions?: ProviderActions }) {
  const t = makeT(words);
  return (
    <div className="flex flex-col gap-5">
      <p data-part="wp-templates-only" className={`${noteBox} !mt-0 font-semibold`}>
        {t("wp.rule")}
      </p>
      <ul className="m-0 flex list-none flex-col gap-4 p-0">
        {rows.map((r) => (
          <li key={r.provider}>{(CONNECTABLE as readonly string[]).includes(r.provider) && r.available ? <Connectable words={words} row={r} isOwner={isOwner} actions={actions} /> : <ComingSoon words={words} provider={r.provider} />}</li>
        ))}
      </ul>
    </div>
  );
}

function ComingSoon({ words, provider }: { words: Words; provider: Provider }) {
  const t = makeT(words);
  return (
    <section data-provider={provider} data-available="0" aria-labelledby={`wp-${provider}`} className="rounded-xl border border-line bg-surface p-4">
      <h2 id={`wp-${provider}`} className="m-0 flex flex-wrap items-baseline gap-3 text-lg font-semibold">
        {t(`wp.name.${provider}`)}
        <span className="text-sm font-normal text-muted">{t("wp.soon")}</span>
      </h2>
      <p className={fieldHelp}>
        {t("wp.tell")}{" "}
        <a className="font-semibold text-brand-text underline underline-offset-4" href={`mailto:${ADDRESSES.hello}?subject=${encodeURIComponent(t("wp.tell.subject"))}`}>
          {ADDRESSES.hello}
        </a>
      </p>
    </section>
  );
}

function Connectable({ words, row, isOwner, actions }: { words: Words; row: ProviderRow; isOwner: boolean; actions?: ProviderActions }) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, go] = useTransition();
  const [error, setError] = useState<ProviderError | null>(null);
  const [said, setSaid] = useState<string | null>(null);
  const [key, setKey] = useState("");
  const [secret, setSecret] = useState("");
  const [campaigns, setCampaigns] = useState<{ template: string; campaignName: string }[]>([{ template: "", campaignName: "" }]);
  const [template, setTemplate] = useState("");
  const [language, setLanguage] = useState<(typeof LANGS)[number]>("en");
  const [sure, setSure] = useState(false);
  const [copied, setCopied] = useState<"idle" | "ok" | "fail">("idle");
  const p = row.provider;
  const connected = row.status !== "not_connected";
  const can = isOwner && actions !== undefined && !busy;
  const run = (fn: () => Promise<ProviderReply>, ok: string, after?: () => void) =>
    go(async () => {
      setSaid(null);
      const r = await fn().catch((): ProviderReply => ({ ok: false, error: "down" }));
      if (r.ok) {
        setError(null);
        setSaid(ok);
        after?.();
        router.refresh();
      } else setError(r.error);
    });
  const aisensyReady = p !== "aisensy" || campaigns.some((c) => c.template.trim() !== "" && c.campaignName.trim() !== "");
  const caps = [
    ["wp.cap.send", row.capabilities.sendTemplate],
    ["wp.cap.receive", row.capabilities.receiveMessages],
    ["wp.cap.status", row.capabilities.deliveryStatus],
  ] as const;
  return (
    <section data-provider={p} data-status={row.status} aria-labelledby={`wp-${p}`} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
      <h2 id={`wp-${p}`} className="m-0 flex flex-wrap items-baseline gap-3 text-lg font-semibold">
        {t(`wp.name.${p}`)}
        <span data-part="wp-status" className="rounded-md border border-line bg-surface-2 px-2.5 py-0.5 text-sm font-semibold">
          {t(`wp.status.${row.status}`)}
        </span>
        {row.keyLast4 ? <span className="text-sm font-normal text-muted">{t("wp.key.last4", { last4: row.keyLast4 })}</span> : null}
      </h2>
      {row.planNote ? <p data-part="wp-plan" lang="en" className="m-0 text-base">{row.planNote}</p> : null}
      <ul className="m-0 flex list-none flex-wrap gap-x-5 gap-y-1 p-0 text-sm">
        {caps.map(([k, on]) => (
          <li key={k} data-cap={k} data-on={on ? "1" : "0"} className={on ? "" : "text-muted"}>
            {on ? "✓ " : "– "}
            {t(on ? k : (`${k}.off` as typeof k))}
          </li>
        ))}
      </ul>
      {p === "aisensy" ? <p className={fieldHelp}>{t("wp.aisensy.sendonly")}</p> : null}

      {connected ? (
        <p data-part="wp-not-yet" className={`${noteBox} !mt-0`}>
          {t("wp.not_yet")}
        </p>
      ) : null}
      {connected ? (
        <ul data-part="wp-checklist" className="m-0 flex list-none flex-col gap-1 p-0">
          {row.checklist.map((c) => (
            <li key={c.id} data-check={c.id} data-done={c.done ? "1" : "0"}>
              <label className="flex min-h-11 items-start gap-3 text-base">
                <input type="checkbox" checked={c.done} onChange={(e) => actions && run(() => actions.checklist(p, c.id, e.target.checked), t("wp.check.saved"))} className="mt-1 size-5" disabled={!can} />
                <span>{t(`wp.check.${c.id}`, { provider: t(`wp.name.${p}`) })}</span>
              </label>
            </li>
          ))}
        </ul>
      ) : null}

      {isOwner ? (
        <>
          <form
            data-part="wp-connect"
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (!actions) return;
              const body = { apiKey: key, ...(p === "interakt" && secret.trim() !== "" ? { webhookSecret: secret } : {}), ...(p === "aisensy" ? { campaigns } : {}) };
              // the key is cleared as soon as it is sent: it is never shown again
              run(() => actions.connect(p, body), t("wp.saved"), () => {
                setKey("");
                setSecret("");
              });
            }}
          >
            <label htmlFor={`wp-key-${p}`} className="text-sm font-semibold">
              {t("wp.key.label")}
            </label>
            <SecretInput id={`wp-key-${p}`} value={key} onChange={(e) => setKey(e.target.value)} className="min-h-11 w-full rounded-lg border border-edge bg-surface px-3 text-base" disabled={!can} />
            <p className={fieldHelp}>{t(`wp.key.help.${p}`)}</p>
            {p === "interakt" ? (
              <>
                <label htmlFor="wp-secret" className="text-sm font-semibold">
                  {t("wp.secret.label")}
                </label>
                <SecretInput id="wp-secret" value={secret} onChange={(e) => setSecret(e.target.value)} className="min-h-11 w-full rounded-lg border border-edge bg-surface px-3 text-base" disabled={!can} />
                <p className={fieldHelp}>{t("wp.secret.help")}</p>
              </>
            ) : (
              <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
                <legend className="text-sm font-semibold">{t("wp.campaigns.label")}</legend>
                <p className={fieldHelp}>{t("wp.campaigns.help")}</p>
                {campaigns.map((c, i) => (
                  <div key={i} className="flex flex-wrap gap-2">
                    <input {...NOT_A_LOGIN} aria-label={t("wp.campaigns.template", { n: i + 1 })} value={c.template} placeholder={t("wp.campaigns.template", { n: i + 1 })} onChange={(e) => setCampaigns((all) => all.map((x, j) => (j === i ? { ...x, template: e.target.value } : x)))} className="min-h-11 min-w-0 flex-1 basis-40 rounded-lg border border-edge bg-surface px-3 text-base" disabled={!can} />
                    <input {...NOT_A_LOGIN} aria-label={t("wp.campaigns.name", { n: i + 1 })} value={c.campaignName} placeholder={t("wp.campaigns.name", { n: i + 1 })} onChange={(e) => setCampaigns((all) => all.map((x, j) => (j === i ? { ...x, campaignName: e.target.value } : x)))} className="min-h-11 min-w-0 flex-1 basis-40 rounded-lg border border-edge bg-surface px-3 text-base" disabled={!can} />
                  </div>
                ))}
                {campaigns.length < 20 ? (
                  <button type="button" className={`${btnQuiet} self-start`} onClick={() => setCampaigns((all) => [...all, { template: "", campaignName: "" }])} disabled={!can}>
                    {t("wp.campaigns.add")}
                  </button>
                ) : null}
              </fieldset>
            )}
            <button type="submit" className={`${btnMain} self-start`} disabled={!can || key.trim().length < 8 || !aisensyReady}>
              {connected ? t("wp.replace") : t("wp.connect")}
            </button>
          </form>

          {connected ? (
            <div data-part="wp-test" className="flex flex-col gap-2 border-t border-line pt-3">
              <h3 className="m-0 text-base font-semibold">{t("wp.test.h")}</h3>
              <p className={fieldHelp}>{t("wp.test.help")}</p>
              <div className="flex flex-wrap gap-2">
                <input aria-label={t("wp.test.template")} placeholder={t("wp.test.template")} value={template} onChange={(e) => setTemplate(e.target.value)} className="min-h-11 min-w-0 flex-1 basis-48 rounded-lg border border-edge bg-surface px-3 text-base" disabled={!can} />
                <select aria-label={t("wp.test.language")} value={language} onChange={(e) => setLanguage(e.target.value as (typeof LANGS)[number])} className="min-h-11 rounded-lg border border-edge bg-surface px-3 text-base" disabled={!can}>
                  {LANGS.map((l) => (
                    <option key={l} value={l}>
                      {l}
                    </option>
                  ))}
                </select>
                <button type="button" className={btnQuiet} disabled={!can || !/^[A-Za-z0-9_]{1,80}$/.test(template)} onClick={() => actions && run(() => actions.test(p, template, language), t("wp.test.sent"))}>
                  {t("wp.test.go")}
                </button>
              </div>
            </div>
          ) : null}

          {p === "interakt" && connected && row.webhookUrl ? (
            <div data-part="wp-webhook" className="flex flex-col gap-2 border-t border-line pt-3">
              <h3 className="m-0 text-base font-semibold">{t("wp.webhook.h")}</h3>
              <div className="flex flex-wrap items-center gap-2">
                <code dir="ltr" className="min-w-0 flex-1 basis-60 rounded-lg bg-surface-2 p-2 text-sm [overflow-wrap:anywhere]">{row.webhookUrl}</code>
                <button type="button" className={btnQuiet} onClick={() => void copyToClipboard(row.webhookUrl as string).then((ok) => setCopied(ok ? "ok" : "fail"))}>
                  {copied === "ok" ? t("wp.copied") : t("wp.copy")}
                </button>
              </div>
              <p className={fieldHelp}>{t("wp.webhook.help")}</p>
            </div>
          ) : null}

          {connected ? (
            <div data-part="wp-remove" className="flex flex-col gap-2 border-t border-line pt-3">
              <p className={fieldHelp}>{t("wp.remove.help")}</p>
              {sure ? (
                <div className="flex flex-wrap gap-3">
                  <button type="button" className={btnMain} disabled={!can} onClick={() => actions && run(() => actions.disconnect(p), t("wp.removed"), () => setSure(false))}>
                    {t("wp.remove.yes")}
                  </button>
                  <button type="button" className={btnQuiet} onClick={() => setSure(false)}>
                    {t("wp.remove.no")}
                  </button>
                </div>
              ) : (
                <button type="button" className={`${btnQuiet} self-start`} disabled={!can} onClick={() => setSure(true)}>
                  {t("wp.remove")}
                </button>
              )}
            </div>
          ) : null}
        </>
      ) : (
        <p className={fieldHelp}>{t("wp.owner")}</p>
      )}
      {said ? <p role="status" className={okBox}>{said}</p> : null}
      {error ? (
        <p role="alert" data-part="wp-error" className={alertBox}>
          {t(`wp.err.${error}`)}
        </p>
      ) : null}
    </section>
  );
}
