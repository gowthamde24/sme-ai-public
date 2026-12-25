import type { StoreSettings } from "@/lib/api/visits";
import type { SellForm, SellStyle } from "@/lib/sell/types";
import type { TalkTraining } from "@/lib/talk-training/types";

/**
 * What the screen knows about a workspace's setup (job BJ), all read from the API with the Owner's own token. A part that could not be read is null: nothing is guessed, and a workspace whose facts are unknown is
 * never treated as brand new (the wizard is not shown on a failed read).
 * The guided questions (guided setup v1, 22 Dec 2026) add `role`, `profile`, `sell`, `talk`, `callback` and `canAsk`: left out (undefined) = that question is not asked, which keeps the four-step wizard of job BJ.
 */
export type SetupFacts = {
  shop: string;
  /** The shop hours: `saved` = the business has saved its own (the API's `is_default` is false). */
  hours: { settings: StoreSettings; saved: boolean } | null;
  /** How many sarees the catalogue has (at most the number asked for: 0 or 1+). */
  sarees: number | null;
  /** Automatic sending and the quiet hours, as the API says. */
  sending: { auto: boolean; quietStart: number; quietEnd: number; platformOn: boolean } | null;
  /** Members of the workspace (a count): used only to say there is no invitation API yet. */
  members: number | null;
  /** Who is setting up: the street address is the Owner's only. */
  role?: "owner" | "admin";
  /**
   * The business profile (`GET /workspace/profile`): the name, the town, the languages (sent back unchanged: the save needs at least one) and the street address.
   * TODO(maps_url): another PR adds `maps_url` (a Google Maps link) to the workspace profile; read it here and add its field to the address step (AddressStep in GuidedSteps.tsx) when that key exists.
   */
  profile?: { name: string; town: string; languages: string[]; address: { line: string; area: string; pincode: string } } | null;
  /** How the business lists what it sells: its style, and for products whether that list is the catalogue (the only products list the web can save to). */
  sell?: { style: SellStyle; catalogue: boolean } | null;
  /** Voice & tone's whole talk-training document (the Owner's; its PUT sends the whole document, so the never-say question changes `neverSay` and sends the rest back as it was read). */
  talk?: { training: TalkTraining } | null;
  /** Voice & tone's "who should the assistant say it will check with" (`follow_up_with`, the Owner's). */
  callback?: { /** null: the API did not say (nothing is preselected) */ value: "owner" | "team" | "name" | null; name: string | null; /** somebody chose it (false: the business type's default) */ saved?: boolean } | null;
  /** Ready "never say" phrases to tap (guided setup question 6), by the language of the phrase: the shop's own calling languages, the first one shown first. Made on the server from the business type (lib/examples/never-ideas.ts); left out = none offered. */
  neverIdeas?: Partial<Record<"en" | "te" | "hi" | "kn", readonly string[]>>;
  /** The assistant's notes test (`POST /ai-assistant/context/test`) is on: the "try it" question is offered. */
  canAsk?: boolean;
};

type ItemSave = import("@/components/v2/app/catalogue/catalogue-types").SaveInput;
type ItemDone = import("@/components/v2/app/catalogue/catalogue-types").ItemOutcome;

/** A closed answer of the guided saves: the error is already a sentence (or a `gs.err.*` key the step turns into one). */
export type GuidedResult = { ok: true } | { ok: false; error: string };

export type SetupActions = {
  saveHours: (settings: Omit<StoreSettings, "is_default">) => Promise<{ ok: true; message: string; settings: StoreSettings } | { ok: false; error: string }>;
  saveItem: (itemId: string, input: ItemSave) => Promise<ItemDone>;
  /** Settings > Business's own save (`saveBusinessAction`): a form with `name`, `town`, `languages` and, from the Owner, `address_line`, `area`, `pincode`. */
  saveBusiness?: (prev: unknown, form: FormData) => Promise<{ ok: true } | { ok: false; error: string } | undefined>;
  /** What you sell's own save (`saveEntryAction`): one entry, `extra.freshId` = the id made for it on this device (a retry is the same entry). */
  saveEntry?: (style: SellStyle, id: string | null, form: SellForm[SellStyle], extra?: { freshId?: string }) => Promise<{ ok: true; data: unknown } | { ok: false; error: string }>;
  /** Voice & tone's own save (`saveTalkTrainingAction`): the WHOLE talk-training document. */
  saveTalk?: (doc: TalkTraining) => Promise<{ ok: true; data: unknown } | { ok: false; error: string }>;
  /** Voice & tone's "check with" save (`saveSpeaksAction` with `followUp` only). */
  saveFollowUp?: (change: { followUp: { value: "owner" | "team" | "name"; name?: string } }) => Promise<{ ok: true; data: unknown } | { ok: false; error: string }>;
  /** One question to the assistant's notes test: its answer, or that it would pass the question to the owner. */
  ask?: (question: string) => Promise<{ ok: true; answer: string; handOver: boolean } | { ok: false; error: string }>;
};

export type SetupWords = Readonly<Record<string, string>>;
