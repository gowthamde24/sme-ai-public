"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import type { TypeGroup, TypeWords } from "@/components/v2/auth/TypeCombobox";
import { type QuickWords, TypeQuick } from "@/components/v2/auth/TypeQuick";
import { authSubmit } from "@/components/v2/auth/ui";

/**
 * Step 1 of the sign-up on ONE screen (owner, 14 Dec 2026: the first screens must not be "too lengthy to scroll"): "What does your business do?" (a few words pick the type), six quick picks, "More types" on demand,
 * then Continue goes on to step 2 (any kind, "Other" included: what an "Other" business is gets asked at the first-login set-up). `carry`: the utm_* tags of the address ("utm_source=ig&..."), kept on the way to step 2.
 */
export function SignupTypePicker({ groups, words, quick, next, otherId, carry = "" }: { groups: readonly TypeGroup[]; words: TypeWords; quick: QuickWords; next: string; otherId: string | null; carry?: string }) {
  const router = useRouter();
  const [chosen, setChosen] = useState<string | null>(null);
  return (
    <div className="flex flex-col">
      <TypeQuick groups={groups} words={words} quick={quick} otherId={otherId} askOther={false} onChange={setChosen} />
      <div className="sticky bottom-0 -mx-6 mt-5 border-t border-line bg-surface px-6 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3 sm:static sm:mx-0 sm:border-0 sm:p-0" data-part="signup-continue">
        <button type="button" disabled={chosen === null} onClick={() => chosen && router.push(`/signup?type=${encodeURIComponent(chosen)}${carry ? `&${carry}` : ""}`)} className={`${authSubmit} w-full disabled:opacity-50`}>
          {next}
        </button>
      </div>
    </div>
  );
}
