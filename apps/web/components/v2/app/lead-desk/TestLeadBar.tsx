"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { alertBox, btnQuiet, noteBox } from "../ui";
import { makeT, type Words } from "../words";

/**
 * A lead a source card's Test button made (C1's `is_test`): a plain "Test lead" note and, for the Owner and the Admin, "Remove test lead" (it archives the lead; nothing is deleted). It is only drawn for a lead the API marks as a test.
 */
export function TestLeadBar({ words, canRemove, remove, backHref }: { words: Words; canRemove: boolean; remove: () => Promise<{ ok: true } | { ok: false; error: "forbidden" | "down" }>; backHref: string }) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, go] = useTransition();
  const [error, setError] = useState<string | null>(null);
  return (
    <div data-part="test-lead" className={`${noteBox} flex flex-wrap items-center gap-3`}>
      <span className="font-semibold">{t("tl.badge")}</span>
      <span className="text-sm text-muted">{t("tl.note")}</span>
      {canRemove ? (
        <button
          type="button"
          className={btnQuiet}
          disabled={busy}
          onClick={() =>
            go(async () => {
              const r = await remove().catch((): { ok: false; error: "down" } => ({ ok: false, error: "down" }));
              if (r.ok) router.push(backHref);
              else setError(t(`tl.err.${r.error}`));
            })
          }
        >
          {t("tl.remove")}
        </button>
      ) : null}
      {error ? (
        <p role="alert" className={alertBox}>
          {error}
        </p>
      ) : null}
    </div>
  );
}
