/**
 * What the cards on Today ask of the server and what they get back. The functions are server actions bound to the workspace (app/app/tenants/[tenantId]/today-actions.ts); the cards only see
 * this shape, so a test hands them plain functions. A result carries OUR sentence (never text from the API): `message` for the toast of a success, `error` for a refusal, with `mfa` when the
 * second factor is missing (the card then offers the way to the Security page) and `stale` when the card is out of date (the page is read again).
 */
import type { AskHow, AskOutcome } from "@/lib/api/ask-consent";
import type { OutboxLanguage } from "@/lib/api/outbox";

import type { ProposalActions } from "../visits/actions-types";
import type { BookFromCall } from "../calls/book-from-call-types";
import type { AskConfirmation } from "../visits/ConfirmationBox";

export type DecisionResult = { ok: true; message: string; /** edit only: the words as they now are */ text?: string } | { ok: false; error: string; mfa?: boolean; stale?: boolean };

export type TodayActions = {
  approveMessage: (id: string) => Promise<DecisionResult>;
  rejectMessage: (id: string) => Promise<DecisionResult>;
  editMessage: (id: string, text: string) => Promise<DecisionResult>;
  approveCall: (id: string) => Promise<DecisionResult>;
  /** "Offer a store visit" (job AS): the call is declined and a message offering a visit goes to the outbox, in the language of the request. */
  offerVisit: (id: string, language: OutboxLanguage) => Promise<DecisionResult>;
  /** Confirm, move or cancel a visit Agent OWL proposed (and the free times to move it to). null: the cards offer no buttons. */
  visit: ProposalActions | null;
  /** A Lead Finder business on its row (owner, 5 Nov), as on the Prospects page: Call = the Owner's yes (it becomes ready to call and its practice call opens: nothing is dialled), Skip. Absent or null: the rows offer no buttons. */
  prospect?: { skip: (id: string) => Promise<DecisionResult> } | null;
  /** "Done" on a caller who asked for a person or agreed a visit (C1 #347, #354): the team called back. Optional: a screen without it offers no Done. */
  callHandled?: (id: string, /** the same person's other calls for the same visit: settled together */ also?: readonly string[]) => Promise<DecisionResult>;
  /** "Book this visit" on a caller who asked for a visit (C1, 22 Dec 2026; Owner, Admin, Sales): one press books it and saves the caller as a customer; nothing is sent. Absent: no button. The free times come from `visit.slots`. */
  bookFromCall?: BookFromCall;
  /** will the caller of this call get the WhatsApp confirmation? (the box beside "Book this visit") */
  callConfirmation?: AskConfirmation;
  /** "Done" on a price question or a promise (C1 `POST /price-asks/{id}/answered`; Owner, Admin and Sales): the person answered, the item leaves Today. Optional: a screen without it offers no Done. */
  priceAskAnswered?: (id: string) => Promise<DecisionResult>;
  /** "Done" on "Enquired again" (C1 #810; Owner, Admin and Sales): a person handled it; `id` is the LEAD's. Optional: a screen without it offers no Done. */
  enquiryDone?: (leadId: string) => Promise<DecisionResult>;
  /** "Move the visit" / "Cancel the visit" (accept) or "Leave it" (decline) on a caller's wish to change a visit (C1, 27 Dec 2026; Owner, Admin, Sales); `id` is the request's. Optional: a screen without it offers no buttons, only the call. */
  /** "They asked not to be called" / "No, calls are fine" on a call (C1, 27 Dec 2026; Owner and Admin); `id` is the CALL's. Optional: a screen without it offers no answer buttons, only "Read the call". */
  refusalAnswer?: (callId: string, answer: "asked" | "fine") => Promise<DecisionResult>;
  visitChange?: (id: string, decision: "accept" | "decline") => Promise<DecisionResult>;
  /** "Not now" on the two-step sign-in heads-up (the Owner; C1 #1357): it is hidden for 30 days and may come back. Optional: a screen without it offers no "Not now". */
  twoStepLater?: () => Promise<DecisionResult>;
  /** "Ask first" on a plan that left out people whose consent is unknown (the Owner; owner, 14 Nov): ask them on WhatsApp, or confirm they agreed; or close the item. Absent or null: the card shows no buttons. */
  askFirst?: { ask: (taskId: string, how: AskHow) => Promise<AskOutcome>; dismiss: (taskId: string) => Promise<{ ok: boolean }> } | null;
};
