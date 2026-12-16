import { appT } from "@/i18n/app";
import type { Lang } from "@/i18n/lang";
import { signupT } from "@/i18n/signup";
import { claimReasonKey } from "@/lib/api/signup-open";

/**
 * The free start was not given (the set-up's claim or Billing's "Claim your free start"; C1's signup.md): ONE plain sentence for the claim's closed word, in the person's language (`su.claim.*`, the same words in both places), never
 * the word itself. A word the web does not know yet is the calm generic sentence. SERVER ONLY (the dictionaries).
 */
export function freeStartRefusal(lang: Lang, reason: string | null): string {
  const key = claimReasonKey(reason);
  return key ? signupT(lang)(key) : appT(lang)("bv6.err.generic");
}
