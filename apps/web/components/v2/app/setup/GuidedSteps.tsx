"use client";

import { Check } from "lucide-react";
import * as React from "react";

import { LANGUAGE_NAMES, type Lang } from "@/i18n/lang";
import { QTY_UNITS, type QtyUnit, type SellStyle } from "@/lib/sell/types";

import { say, type TodayWords } from "../today/today-words";
import { DictInput, DictTextarea } from "../voice-input/Dictatable";
import { errorLine, field, help, label, okLine, primary, secondary } from "../visits/styles";
import { FOLLOW_UP_NAME_MAX, followUpName } from "@/lib/talk-training/speaks";
import { LIMITS, sameWords } from "@/lib/talk-training/types";

import { PRICE_FIELDS, highUnreadable, namesOf, neverSayProblem, phrasesOf, rangeBackwards, rowFilled, sellFormOf, withIds, type PriceField, type PriceRow } from "./guided-logic";
import type { SoldName } from "./guided-steps";
import type { SetupActions, SetupFacts } from "./types";

/**
 * The guided questions of the setup (guided setup v1, owner 22 Dec 2026): one plain question each, typed or spoken (every free-text field has the microphone of Dictatable), each saved through an action that
 * already exists (Settings > Business, What you sell, the AI employees, the assistant's notes test). "Skip" and "Back" are the wizard's own (SetupWizard.tsx); each step here only has its "Save and continue".
 */
type Profile = NonNullable<SetupFacts["profile"]>;
type ListStyle = Exclude<SellStyle, "products">;

/** A refusal as a sentence: a closed code has its `gs.err.*` sentence, an unknown code is "could not save", a sentence the action already wrote in the person's language is shown as it is. */
export function errorText(words: TodayWords, error: string): string {
  if (error.trim() === "") return say(words, "gs.err.failed");
  if (words[`gs.err.${error}`]) return say(words, `gs.err.${error}`);
  return /^[a-z_]+$/.test(error) ? say(words, "gs.err.failed") : error;
}

function Field({ id, text, hint, error, children }: { id: string; text: string; hint?: string; /** a line beside the field that cannot be read (red, announced) */ error?: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <label htmlFor={id} className={label}>
        {text}
      </label>
      {children}
      {hint ? <p className={help}>{hint}</p> : null}
      {error ? (
        <p role="alert" className={`${errorLine} mt-1`}>
          {error}
        </p>
      ) : null}
    </div>
  );
}
function Problem({ text }: { text: string | null }) {
  return text ? (
    <p role="alert" className={errorLine}>
      {text}
    </p>
  ) : null;
}
function SaveButton({ words, busy }: { words: TodayWords; busy: boolean }) {
  return (
    <div>
      <button type="submit" disabled={busy} className={primary}>
        {say(words, busy ? "gs.saving" : "gs.save")}
      </button>
    </div>
  );
}

/** The form Settings > Business sends: the name and town, the languages as they are (the save needs at least one), and from the address step the three address fields. */
function businessForm(p: Profile, address: boolean): FormData {
  const f = new FormData();
  f.set("name", p.name);
  f.set("town", p.town);
  for (const l of p.languages) f.append("languages", l);
  if (address) {
    f.set("address_line", p.address.line);
    f.set("area", p.address.area);
    f.set("pincode", p.address.pincode);
  }
  return f;
}

/** Question 1: the shop's name and its town (Settings > Business's own save: the Owner through the workspace profile, an Admin through the older profile). */
export function NameStep({ words, profile, save, onSaved }: { words: TodayWords; profile: Profile; save: NonNullable<SetupActions["saveBusiness"]>; onSaved: (p: Profile) => void }) {
  const [name, setName] = React.useState(profile.name);
  const [town, setTown] = React.useState(profile.town);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    const next = { ...profile, name: name.trim(), town: town.trim() };
    if (next.name === "") return setProblem(say(words, "gs.err.name"));
    setProblem(null);
    setBusy(true);
    const out = await save(undefined, businessForm(next, false));
    setBusy(false);
    if (!out?.ok) return setProblem(errorText(words, out?.error ?? "failed"));
    onSaved(next);
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-step="name">
      <Field id="gs-name" text={say(words, "gs.name.label")}>
        <DictInput id="gs-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} autoComplete="organization" disabled={busy} className={field} />
      </Field>
      <Field id="gs-town" text={say(words, "gs.town.label")} hint={say(words, "gs.town.help")}>
        <DictInput id="gs-town" value={town} onChange={(e) => setTown(e.target.value)} maxLength={80} autoComplete="address-level2" disabled={busy} className={field} />
      </Field>
      <Problem text={problem} />
      <SaveButton words={words} busy={busy} />
    </form>
  );
}

/** Question 2 (the Owner only): the street address, the area and the PIN code, through the same save. */
export function AddressStep({ words, profile, save, onSaved }: { words: TodayWords; profile: Profile; save: NonNullable<SetupActions["saveBusiness"]>; onSaved: (p: Profile) => void }) {
  const [line, setLine] = React.useState(profile.address.line);
  const [area, setArea] = React.useState(profile.address.area);
  const [pin, setPin] = React.useState(profile.address.pincode);
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    const next = { ...profile, address: { line: line.trim(), area: area.trim(), pincode: pin.trim() } };
    if (next.address.pincode !== "" && !/^[1-9][0-9]{5}$/.test(next.address.pincode)) return setProblem(say(words, "gs.err.pincode"));
    setProblem(null);
    setBusy(true);
    const out = await save(undefined, businessForm(next, true));
    setBusy(false);
    if (!out?.ok) return setProblem(errorText(words, out?.error ?? "failed"));
    onSaved(next);
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-step="address">
      <Field id="gs-line" text={say(words, "gs.address.line")}>
        <DictInput id="gs-line" value={line} onChange={(e) => setLine(e.target.value)} maxLength={160} autoComplete="address-line1" disabled={busy} className={field} />
      </Field>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="gs-area" text={say(words, "gs.address.area")}>
          <DictInput id="gs-area" value={area} onChange={(e) => setArea(e.target.value)} maxLength={80} disabled={busy} className={field} />
        </Field>
        <Field id="gs-pin" text={say(words, "gs.address.pin")}>
          <DictInput id="gs-pin" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" maxLength={6} autoComplete="postal-code" disabled={busy} className={field} />
        </Field>
      </div>
      {/* TODO(maps_url): the Google Maps link field goes here once the workspace profile has `maps_url` (another PR); send it with the same save */}
      <Problem text={problem} />
      <SaveButton words={words} busy={busy} />
    </form>
  );
}

/**
 * Question 4 for a business that lists services, courses, properties or price-list lines: the names, one per line. An entry of these styles cannot be saved without its price (the API refuses it), so the names
 * are kept on this device, each with the id it will be saved under, and question 5 saves each one with its price.
 */
export function SellStep({ words, style, names, onSaved }: { words: TodayWords; style: ListStyle; names: readonly SoldName[]; onSaved: (names: SoldName[]) => void }) {
  const [text, setText] = React.useState(() => names.map((n) => n.name).join("\n"));
  const [problem, setProblem] = React.useState<string | null>(null);
  function submit(e: React.FormEvent) {
    e.preventDefault();
    const list = namesOf(text);
    if (list.length === 0) return setProblem(say(words, "gs.sell.err.empty"));
    setProblem(null);
    onSaved(withIds(list, names, () => crypto.randomUUID()));
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-step="sell">
      <div>
        <label htmlFor="gs-names" className={label}>
          {say(words, "gs.sell.label")}
        </label>
        <DictTextarea id="gs-names" value={text} onChange={(e) => setText(e.target.value)} rows={6} maxLength={3000} placeholder={say(words, `gs.sell.ph.${style}`)} className={`${field} py-2`} />
        <p className={help}>{say(words, "gs.sell.help")}</p>
      </div>
      <Problem text={problem} />
      <div>
        <button type="submit" className={primary}>
          {say(words, "gs.sell.go")}
        </button>
      </div>
    </form>
  );
}

const FIELD_KEY: Readonly<Record<ListStyle, Partial<Record<PriceField, string>>>> = {
  services: { low: "gs.prices.low", high: "gs.prices.high" },
  courses: { low: "gs.prices.fee", batch: "gs.prices.batch" },
  properties: { low: "gs.prices.price", location: "gs.prices.location", size: "gs.prices.size" },
  pricelist: { low: "gs.prices.rate", moq: "gs.prices.moq" },
};
const NUMERIC: ReadonlySet<PriceField> = new Set(["low", "high", "size", "moq"]);

/**
 * Question 5: for each name of question 4, its lowest and highest price (a service: the lowest is its price, a highest above it marks it "from"), or the one price and the one or two other things a course, a
 * property or a price-list line needs. Each filled row is saved through What you sell's own save under the id made for it (a second press is a retry, never a second entry); a row left empty is not saved.
 */
export function PricesStep({ words, style, names: given, save, onSaved, onProgress }: { words: TodayWords; style: ListStyle; names: readonly SoldName[]; save: NonNullable<SetupActions["saveEntry"]>; onSaved: (names: SoldName[]) => void; /** some rows saved and some refused: what was saved is remembered (a retry sends only the rest) */ onProgress: (names: SoldName[]) => void }) {
  const [names, setNames] = React.useState<readonly SoldName[]>(given);
  const [rows, setRows] = React.useState<Record<string, PriceRow>>({});
  const [errors, setErrors] = React.useState<Record<string, string>>({});
  const [problem, setProblem] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [unit, setUnit] = React.useState<QtyUnit | "">("");
  const counted = style === "pricelist" && names.some((n) => !n.saved);
  const fields = PRICE_FIELDS[style];
  const set = (id: string, f: PriceField, v: string) => setRows((cur) => ({ ...cur, [id]: { ...cur[id], [f]: v } }));
  if (names.length === 0) return <p className="text-base text-muted" data-step="prices">{say(words, "gs.prices.none")}</p>;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    const todo = names.filter((n) => !n.saved && rowFilled(style, rows[n.id] ?? {}));
    const unreadable = todo.find((n) => highUnreadable(rows[n.id] ?? {}));
    if (unreadable) return setProblem(say(words, "gs.prices.err.high", { name: unreadable.name }));
    const backwards = todo.find((n) => rangeBackwards(rows[n.id] ?? {}));
    if (backwards) return setProblem(say(words, "gs.prices.err.range", { name: backwards.name }));
    if (todo.length === 0 && names.some((n) => !n.saved)) return setProblem(say(words, "gs.prices.err.empty"));
    if (counted && unit === "") return setProblem(say(words, "jobs.sell.err.unit"));
    setProblem(null);
    setBusy(true);
    const nextErrors: Record<string, string> = {};
    let next = [...names];
    for (const n of todo) {
      const out = await save(style, null, sellFormOf(style, n.name, rows[n.id] ?? {}, unit === "" ? null : unit), { freshId: n.id });
      if (out.ok) next = next.map((x) => (x.id === n.id ? { ...x, saved: true } : x));
      else nextErrors[n.id] = errorText(words, out.error);
    }
    setBusy(false);
    setErrors(nextErrors);
    setNames(next);
    if (Object.keys(nextErrors).length > 0) {
      onProgress(next);
      return setProblem(say(words, "gs.prices.err.some"));
    }
    onSaved(next);
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-step="prices">
      {style === "services" ? <p className="text-sm text-muted">{say(words, "gs.prices.from")}</p> : null}
      {counted ? (
        <Field id="gs-unit" text={say(words, "gs.prices.unit")} hint={say(words, "gs.prices.unit.help")}>
          <select id="gs-unit" value={unit} onChange={(e) => setUnit(e.target.value as QtyUnit | "")} disabled={busy} className={field}>
            {(["", ...QTY_UNITS] as const).map((u) => (
              <option key={u} value={u}>
                {say(words, u === "" ? "jobs.sell.unit.pick" : `jobs.sell.unit.${u}`)}
              </option>
            ))}
          </select>
        </Field>
      ) : null}
      <ul className="flex flex-col gap-3">
        {names.map((n, i) => (
          <li key={n.id} className="rounded-xl border border-line p-3" data-row={n.name}>
            <p className="mb-2 text-base font-semibold [overflow-wrap:anywhere]">{n.name}</p>
            {n.saved ? (
              <p role="status" className={okLine}>
                {say(words, "gs.prices.saved")}
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {fields.map((f) => {
                  const id = `gs-p-${i}-${f}`;
                  const text = `${say(words, FIELD_KEY[style][f] ?? "gs.prices.price")}`;
                  // worked out here, not inside the tag: the leak audit reads `style ===` in a tag as an inline style
                  const decimal = NUMERIC.has(f) && !(style === "properties" && f === "low");
                  return (
                    <Field key={f} id={id} text={text} {...(f === "high" && highUnreadable(rows[n.id] ?? {}) ? { error: say(words, "gs.prices.high.unreadable") } : {})}>
                      <DictInput id={id} aria-label={`${text}: ${n.name}`} value={rows[n.id]?.[f] ?? ""} onChange={(e) => set(n.id, f, e.target.value)} inputMode={decimal ? "decimal" : undefined} maxLength={120} disabled={busy} className={field} />
                    </Field>
                  );
                })}
              </div>
            )}
            {errors[n.id] ? (
              <p role="alert" className={`${errorLine} mt-2`}>
                {errors[n.id]}
              </p>
            ) : null}
          </li>
        ))}
      </ul>
      <Problem text={problem} />
      <SaveButton words={words} busy={busy} />
    </form>
  );
}

/**
 * Question 6: what the assistant must never say, as PHRASES ("free delivery", "extra discount"): Voice & tone's never-say list (talk training), which the assistant matches word for word. The phrases already there are
 * shown and kept; new ones are typed one per line. Its save sends the WHOLE document back (the rest as it was read), so nothing else of Voice & tone changes. The Owner's (the API may also ask for the second factor).
 */
export function PromisesStep({ words, talk, ideas, save, onSaved }: { words: TodayWords; talk: NonNullable<SetupFacts["talk"]>; /** ready phrases to tap, by language of the phrase (the shop's calling languages; the first is shown first) */ ideas?: SetupFacts["neverIdeas"]; save: NonNullable<SetupActions["saveTalk"]>; onSaved: (talk: NonNullable<SetupFacts["talk"]>) => void }) {
  const current = talk.training.neverSay;
  const [text, setText] = React.useState("");
  const langs = ideas ? (Object.keys(ideas) as Lang[]).filter((l) => (ideas[l]?.length ?? 0) > 0) : [];
  const [ideaLang, setIdeaLang] = React.useState<Lang | null>(langs[0] ?? null);
  const typed = phrasesOf(text);
  const typedKeys = typed.map(sameWords);
  const savedKeys = current.map(sameWords);
  const full = current.length + typed.length >= LIMITS.neverSay.count;
  // a tap only puts the phrase in the box (a second tap takes it out again); nothing is saved until Save
  function tap(phrase: string) {
    const key = sameWords(phrase);
    setText((typedKeys.includes(key) ? typed.filter((p) => sameWords(p) !== key) : [...typed, phrase]).join("\n"));
  }
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    const added = phrasesOf(text);
    const wrong = neverSayProblem(current, added);
    if (wrong) return setProblem(errorText(words, wrong));
    setProblem(null);
    const next = { ...talk.training, neverSay: [...current, ...added] };
    setBusy(true);
    const out = await save(next);
    setBusy(false);
    if (!out.ok) return setProblem(errorText(words, out.error));
    setText("");
    onSaved({ training: next });
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-step="promises">
      {current.length > 0 ? (
        <div>
          <p className={label}>{say(words, "gs.promises.kept")}</p>
          <ul className="flex flex-wrap gap-2" data-part="kept">
            {current.map((p) => (
              <li key={p} className="rounded-md border border-line bg-surface-2 px-3 py-1 text-sm [overflow-wrap:anywhere]">
                {p}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {ideaLang !== null && ideas?.[ideaLang] ? (
        <div data-part="ideas">
          <p id="gs-never-ideas" className={label}>
            {say(words, "gs.promises.idea.title")}
          </p>
          {langs.length > 1 ? (
            <div role="radiogroup" aria-label={say(words, "gs.promises.idea.lang")} className="mb-2 flex flex-wrap gap-2" data-part="idea-langs">
              {langs.map((l) => (
                <button key={l} type="button" role="radio" aria-checked={ideaLang === l} lang={l} disabled={busy} onClick={() => setIdeaLang(l)} className={`min-h-11 rounded-md border px-3 text-sm ${ideaLang === l ? "border-ink bg-surface-2 font-semibold" : "border-line bg-surface"}`}>
                  {LANGUAGE_NAMES[l].native}
                </button>
              ))}
            </div>
          ) : null}
          <ul aria-labelledby="gs-never-ideas" lang={ideaLang} className="m-0 flex list-none flex-wrap gap-2 p-0" data-part="idea-list">
            {ideas[ideaLang].filter((p) => !savedKeys.includes(sameWords(p))).map((p) => {
              const on = typedKeys.includes(sameWords(p));
              return (
                <li key={p}>
                  <button type="button" aria-pressed={on} data-idea={p} disabled={busy || (!on && full)} onClick={() => tap(p)} className={`inline-flex min-h-11 items-center gap-1.5 rounded-md border px-3 text-sm [overflow-wrap:anywhere] disabled:opacity-60 ${on ? "border-ink bg-surface-2 font-semibold" : "border-line bg-surface"}`}>
                    {on ? <Check aria-hidden="true" className="size-4 shrink-0" /> : null}
                    {p}
                  </button>
                </li>
              );
            })}
          </ul>
          <p className={help}>{say(words, "gs.promises.idea.note")}</p>
        </div>
      ) : null}
      <div>
        <label htmlFor="gs-never" className={label}>
          {say(words, "gs.promises.own")}
        </label>
        <DictTextarea id="gs-never" value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={(LIMITS.neverSay.max + 1) * LIMITS.neverSay.count} placeholder={say(words, "gs.promises.ph")} disabled={busy} className={`${field} py-2`} />
        <p className={help}>{say(words, "gs.promises.help", { n: Math.max(0, LIMITS.neverSay.count - current.length) })}</p>
      </div>
      <Problem text={problem} />
      <SaveButton words={words} busy={busy} />
    </form>
  );
}

/**
 * Question 7 (optional): if a customer asks to speak to a person, who calls back (Voice & tone's "who should the assistant say it will check with", `follow_up_with`): our team, the owner, or a name it says as typed.
 * The assistant does the work; this is only for a customer who asks for a person (owner feedback, 23 Dec 2026). It starts on what the API says (the saved choice, or the business type's own default, which
 * Voice & tone's read gives with `saved: false`) and on nothing when it says nothing: never a guess (planner, 23 Dec). "Skip for now" saves nothing, and so does Save when nothing is chosen or the choice is what
 * was loaded (`onKept`: on to the next question). Saved with Voice & tone's own save, this one setting only. The Owner's.
 */
export function CallbackStep({ words, callback, save, onSaved, onKept }: { words: TodayWords; callback: NonNullable<SetupFacts["callback"]>; save: NonNullable<SetupActions["saveFollowUp"]>; onSaved: (c: NonNullable<SetupFacts["callback"]>) => void; /** nothing new to store */ onKept: () => void }) {
  const [choice, setChoice] = React.useState<"owner" | "team" | "name" | null>(callback.value);
  const [name, setName] = React.useState(callback.value === "name" ? (callback.name ?? "") : "");
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (choice === null) return onKept();
    const clean = choice === "name" ? followUpName(name) : null;
    if (choice === "name" && clean === null) return setProblem(say(words, "sp.err.follow_up"));
    setProblem(null);
    if (choice === callback.value && (choice !== "name" || clean === callback.name)) return onKept();
    setBusy(true);
    const out = await save({ followUp: choice === "name" ? { value: "name", name: clean ?? "" } : { value: choice } });
    setBusy(false);
    if (!out.ok) return setProblem(out.error === "follow_up" ? say(words, "sp.err.follow_up") : errorText(words, out.error));
    onSaved({ value: choice, name: clean, saved: true });
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-step="callback">
      <fieldset>
        <legend className="sr-only">{say(words, "gs.callback.title")}</legend>
        <div className="flex flex-col gap-2">
          {(["team", "owner", "name"] as const).map((v) => (
            <label key={v} className="flex min-h-11 items-center gap-3 rounded-lg border border-line px-3 text-base">
              <input type="radio" name="gs-callback" className="size-5 shrink-0" checked={choice === v} onChange={() => setChoice(v)} disabled={busy} />
              {say(words, v === "team" ? "gs.callback.team" : `vc.follow.${v}`)}
            </label>
          ))}
        </div>
      </fieldset>
      {choice === "name" ? (
        <Field id="gs-callback-name" text={say(words, "vc.follow.name.l")}>
          <DictInput id="gs-callback-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={FOLLOW_UP_NAME_MAX} disabled={busy} className={field} />
        </Field>
      ) : null}
      <Problem text={problem} />
      <SaveButton words={words} busy={busy} />
    </form>
  );
}

/** "Try it": ONE question to the assistant's notes test (`POST /ai-assistant/context/test`): its answer, or that it would pass the question to you. Nothing is sent to a customer. */
export function AskStep({ words, ask }: { words: TodayWords; ask: NonNullable<SetupActions["ask"]> }) {
  const [q, setQ] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [answer, setAnswer] = React.useState<{ answer: string; handOver: boolean } | null>(null);
  const [problem, setProblem] = React.useState<string | null>(null);
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || q.trim() === "") return;
    setBusy(true);
    setProblem(null);
    const out = await ask(q.trim());
    setBusy(false);
    if (!out.ok) return setProblem(errorText(words, out.error));
    setAnswer({ answer: out.answer, handOver: out.handOver });
  }
  return (
    <form onSubmit={submit} className="flex flex-col gap-4" data-step="ask">
      <Field id="gs-ask" text={say(words, "gs.ask.label")} hint={say(words, "gs.ask.help")}>
        <DictInput id="gs-ask" value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} disabled={busy} className={field} />
      </Field>
      <div>
        <button type="submit" disabled={busy || q.trim() === ""} className={secondary}>
          {say(words, busy ? "gs.ask.busy" : "gs.ask.go")}
        </button>
      </div>
      <Problem text={problem} />
      {answer ? (
        <div role="status" className="rounded-xl border border-line bg-surface-2 p-4" data-part="answer">
          {answer.answer.trim() !== "" ? <p className="text-base [overflow-wrap:anywhere]">{answer.answer}</p> : null}
          {answer.handOver ? <p className="mt-2 text-sm text-muted">{say(words, "gs.ask.handover")}</p> : null}
        </div>
      ) : null}
    </form>
  );
}
