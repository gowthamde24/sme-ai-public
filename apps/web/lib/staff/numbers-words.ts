import { SIGN_IN_AGAIN } from "./step-up";

/**
 * The words of the staff console's "Numbers and channels" page (docs/contracts/admin-numbers-channels.md, 16 Dec 2026). English only, like the rest of the console. Client-safe: nothing imported (the owner's small forms load it).
 */
export const EXPIRY_PROVIDERS = ["voicelink", "exotel", "plivo", "other"] as const;
/** The providers a new date can be saved for: a row saved earlier for Plivo still reads. */
export const EXPIRY_CHOICES = EXPIRY_PROVIDERS.filter((p) => p !== "plivo");
export type ExpiryProvider = (typeof EXPIRY_PROVIDERS)[number];
export const EXPIRY_KINDS = ["did", "client", "channel", "other"] as const;
export type ExpiryKind = (typeof EXPIRY_KINDS)[number];
export type ExpiryState = "ok" | "warn" | "soon" | "past";

export const NUM = {
  title: "Numbers and channels",
  intro: "Our phone lines at the providers: free channels, balances, numbers for sale and the dates things run out. Owner, support and finance can read; only the owner changes dates.",
  stockTitle: "Channels and balance",
  freeChannels: "Free channels (last seen by the worker)",
  /** Plivo is not used any more (1 Dec 2026): its last recorded balance is said as that, never as a wallet to top up */
  retiredWallet: "Old phone provider (Plivo, not in use): last recorded balance",
  plivoWallet: (provider: string) => `${provider} balance (recorded by the daily check)`,
  walletUnknownProvider: "Provider",
  lowLimit: (inr: string) => `The staff alert fires below ${inr}.`,
  belowLimit: "Below the alert limit",
  vlTitle: "VoiceLink, read live",
  vlWallet: "VoiceLink wallet",
  vlChannels: "VoiceLink free channels",
  forSale: "Numbers for sale at VoiceLink",
  forSaleText: (mobile: string, landline: string) => `${mobile} mobile, ${landline} landline`,
  orMore: (n: number) => `${n} or more`,
  notRead: "Not read yet",
  seen: (when: string) => `seen ${when} India time`,
  reason: {
    not_set_up: "VoiceLink is not set up on this server (no VoiceLink login), so its live figures are empty.",
    unreachable: "VoiceLink did not answer, so its live figures are empty. Try again in a minute.",
  } as Record<"not_set_up" | "unreachable", string>,
  ourTitle: "Our numbers at VoiceLink",
  ourNone: "No numbers read.",
  inUse: "In use",
  free: "Not in use",
  expired: "Expired",
  noDate: "No date",
  expiresOn: (d: string) => `Runs out ${d}`,
  expTitle: "Expiry dates",
  expIntro: "The staff Alerts list shows each one from 14 days before it runs out.",
  expNone: "No dates set.",
  state: { ok: "Fine", warn: "14 days or less", soon: "7 days or less", past: "Date has gone" } as Record<ExpiryState, string>,
  provider: { voicelink: "VoiceLink", exotel: "Exotel", plivo: "Plivo", other: "Other" } as Record<string, string>,
  kind: { did: "Phone number", client: "Account", channel: "Channels", other: "Other" } as Record<string, string>,
  // the owner's forms
  setTitle: "Set a date (owner)",
  setIntro: "The same provider, kind and label moves the date of the row already there.",
  fProvider: "Provider",
  fKind: "What runs out",
  fLabel: "Label (for example the number, 1 to 80 characters)",
  fDate: "Runs out on",
  fReason: "Reason (3 to 300 characters, in the staff log)",
  setGo: "Save date",
  setDone: "Saved. It shows in the list.",
  removeGo: "Remove",
  removeReason: "Reason for removing (3 to 300 characters)",
  removeConfirm: "Remove this date",
  removeDone: "Removed.",
  cancel: "Cancel",
  formShort: "Fill in every field: a label of 1 to 80 characters without < or >, a date, and a reason of 3 to 300 characters.",
  fail: {
    invalid: "Something in the form is not right: a known provider and kind, a label without < or >, a date not more than a year past or ten years ahead, and a reason of 3 to 300 characters.",
    reason_required: "Write a reason of 3 to 300 characters.",
    no_access: "Only the owner can change expiry dates.",
    not_found: "That date is not there any more (or this part is not available yet).",
    second_confirm_required: SIGN_IN_AGAIN,
    signed_out: "Your staff session ended. Sign in again.",
    unavailable: "That did not go through. Try again in a minute.",
  } as Partial<Record<string, string>> & { unavailable: string },
} as const;

/** Rupees the way India writes them: "₹4,000", "₹812.50". */
export function rupees(n: number): string {
  const whole = Number.isInteger(n);
  return `₹${n.toLocaleString("en-IN", { minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: 2 })}`;
}
