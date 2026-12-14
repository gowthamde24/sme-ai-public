"use client";

import { useRouter } from "next/navigation";

import type { TypeGroup, TypeWords } from "@/components/v2/auth/TypeCombobox";
import { TypeTiles } from "@/components/v2/auth/TypeTiles";

/** Step 1 of the sign-up: the one searchable list; choosing a business type goes on to step 2 at once (any kind, "Other" included: what an "Other" business is gets asked at the first-login set-up, after the account exists). */
/** `carry`: the utm_* tags of the address ("utm_source=ig&..."), kept on the way to step 2. */
export function SignupTypePicker({ groups, words, otherId, carry = "" }: { groups: readonly TypeGroup[]; words: TypeWords; otherId: string | null; carry?: string }) {
  const router = useRouter();
  return <TypeTiles groups={groups} words={words} otherId={otherId} askOther={false} onChoose={(id) => router.push(`/signup?type=${encodeURIComponent(id)}${carry ? `&${carry}` : ""}`)} />;
}
