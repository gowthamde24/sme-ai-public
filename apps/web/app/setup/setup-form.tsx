"use client";

import { Check } from "lucide-react";
import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { type TypeGroup, type TypeOption, type TypeWords, OTHER_MAX, OTHER_MIN } from "@/components/v2/auth/TypeCombobox";
import { authAlert, authChoice, authField, authForm, authHint, authLabel, authSubmit } from "@/components/v2/auth/ui";
import { LANGS, LANGUAGE_NAMES, type Lang } from "@/i18n/lang";
import { LANG_COOKIE, readLang, serializePreference } from "@/i18n/preferences";
import type { CompleteSetupInput, CompleteSetupResult } from "@/lib/api/signup";
import { closest } from "@/lib/packs/match";

// the full list of types opens only when asked ("More types"): its code is not in the first screen's JavaScript
const TypeTiles = dynamic(() => import("@/components/v2/auth/TypeTiles").then((m) => m.TypeTiles), { ssr: false });

export type CompleteSetupAction = (input: CompleteSetupInput) => Promise<CompleteSetupResult>;
/** `quick`: the one-screen words (owner, 14 Dec 2026: "too lengthy to scroll"): the describe box, what was picked, the quick picks, the list link. */
export type SetupWords = {
  type: TypeWords;
  name: string;
  nameHelp: string;
  language: string;
  submit: string;
  error: string;
  /** "Kind of business: {name}" and "Change": shown instead of the question when sign-up already knows the kind */
  known?: string;
  change?: string;
  quick: { what: string; hint: string; picked: string; picks: string; more: string; fewer: string };
};

/** The chosen language becomes the one the app speaks (the same functional cookie the language control writes). */
function rememberLanguage(lang: Lang) {
  document.cookie = serializePreference(LANG_COOKIE, lang, window.location.protocol === "https:");
}

const pill = "inline-flex min-h-11 items-center rounded-full border px-4 text-base font-semibold transition-colors";
const pillOff = "border-edge bg-surface text-ink hover:bg-surface-2";
const pillOn = "border-ink bg-ink text-surface";

/**
 * The first-login set-up on ONE screen (owner, 14 Dec 2026: "should be more simplified, it's too lengthy to scroll"): no scrolling on a laptop or a phone.
 *   1. "What does your business do?": one box; a few words in any language pick the type at once (the "Find my type" matching, lib/packs/match.ts, as the person types). Under it a handful of quick picks (the first type of each
 *      group the API sends: no business type is named or assumed here), and "More types" opens the full list only when asked. "Something else" asks what the business is (2 to 60 letters).
 *   2. The business name.  3. The app's language as four small pills.  The Continue button stays in view (sticky at the foot on a phone).
 * The same answers are sent as before: the kind, the name, the language (and the words of "Something else"). `remembered` is the kind chosen at sign-up: then only "Kind of business: X · Change" is shown.
 */
export function SetupForm({ action, words, lang, groups, remembered = null, otherId = null }: { action: CompleteSetupAction; words: SetupWords; lang: Lang; groups: readonly TypeGroup[]; remembered?: string | null; otherId?: string | null }) {
  const router = useRouter();
  const [error, setError] = useState<{ text: string; english: boolean } | null>(null);
  const [pending, start] = useTransition();
  const all = useMemo(() => groups.flatMap((g) => g.options), [groups]);
  const typed = useMemo(() => all.filter((o) => o.id !== otherId), [all, otherId]);
  const known = remembered !== null ? all.find((o) => o.id === remembered) : undefined;
  const [changing, setChanging] = useState(false);
  const [described, setDescribed] = useState("");
  const [picked, setPicked] = useState<string | null>(known ? known.id : null);
  const [listOpen, setListOpen] = useState(false);
  const [otherText, setOtherText] = useState("");
  // what the words typed point to, at once (nothing below the matcher's floor is guessed)
  const guess = useMemo(() => (described.trim().length >= 3 ? (closest(described, typed) as TypeOption | null) : null), [described, typed]);
  // the server could not list the kinds: the kind the account carries goes as it is (the database decides), and nothing is asked
  const listless = groups.length === 0;
  const chosen = picked ?? guess?.id ?? (listless ? remembered : null);
  const chosenOption = chosen !== null ? all.find((o) => o.id === chosen) : undefined;
  // six quick picks, taken in turn from each group the API sends (the first of each, then the second...): every kind of business gets a near choice, and none is named here
  const picks = useMemo(() => {
    const lists = groups.map((g) => g.options.filter((o) => o.id !== otherId));
    const out: TypeOption[] = [];
    for (let i = 0; out.length < 6 && lists.some((l) => l.length > i); i++) for (const l of lists) if (l[i] && out.length < 6) out.push(l[i]);
    return out;
  }, [groups, otherId]);
  const other = otherId !== null ? all.find((o) => o.id === otherId) : undefined;
  const showKnown = known !== undefined && !changing && words.known !== undefined && words.change !== undefined;
  const noMatch = described.trim().length >= 3 && guess === null && picked === null;
  const choose = (id: string) => {
    setPicked(id);
    setDescribed("");
  };

  return (
    <form
      className={authForm}
      onSubmit={(e) => {
        e.preventDefault();
        const form = new FormData(e.currentTarget);
        setError(null);
        const businessType = chosen ?? "";
        const businessName = String(form.get("business_name") ?? "").trim();
        if (businessType === "") return setError({ text: words.type.none, english: false });
        start(async () => {
          try {
            const language = readLang(String(form.get("language") ?? lang));
            const result = await action({ businessType, language, businessName, ...(otherId !== null && businessType === otherId ? { businessLabel: otherText.trim() } : {}) });
            if (result.ok) {
              rememberLanguage(language);
              router.push("/app");
            } else {
              setError(result.error ? { text: result.error, english: true } : { text: words.error, english: false }); // the API's own sentence is plain English
              if (result.reload) router.refresh();
            }
          } catch {
            setError({ text: words.error, english: false }); // the server could not be reached: nothing was saved
          }
        });
      }}
    >
      <input type="hidden" name="type" value={chosen ?? ""} />
      {listless ? null : showKnown ? (
        <div data-part="type-known" className="flex flex-wrap items-center justify-between gap-2">
          <p className="m-0 mt-2 text-base font-semibold text-ink">{words.known!.replace("{name}", known!.name)}</p>
          <button type="button" className={`${pill} ${pillOff}`} onClick={() => setChanging(true)}>
            {words.change}
          </button>
        </div>
      ) : (
        <div className="flex flex-col" data-part="type-quick">
          <label htmlFor="setup-what" className={authLabel}>
            {words.quick.what}
          </label>
          <input
            id="setup-what"
            type="search"
            value={described}
            maxLength={160}
            autoComplete="off"
            enterKeyHint="next"
            onChange={(e) => {
              setDescribed(e.target.value);
              setPicked(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.nativeEvent.isComposing) e.preventDefault(); // Enter never sends a half-filled form
            }}
            className={authField}
          />
          {chosenOption ? (
            <p role="status" data-part="type-picked" className="m-0 mt-2 flex items-center gap-2 text-base text-ink">
              <Check className="size-5 shrink-0 text-green-text" aria-hidden="true" />
              <span>{words.quick.picked.replace("{name}", "").trim()}</span>{" "}
              <b>{chosenOption.name}</b>
            </p>
          ) : noMatch ? (
            <p role="status" data-part="type-none" className={authHint}>
              {words.type.describeNone ?? words.type.none}
            </p>
          ) : (
            <p className={authHint}>{words.quick.hint}</p>
          )}
          <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={words.quick.picks} data-part="type-picks">
            {picks.map((o) => (
              <button key={o.id} type="button" aria-pressed={o.id === chosen} data-pack-card={o.id} onClick={() => choose(o.id)} className={`${pill} ${o.id === chosen ? pillOn : pillOff}`}>
                {o.name}
              </button>
            ))}
            {other ? (
              <button
                type="button"
                aria-pressed={chosen === other.id}
                data-pack-card={other.id}
                onClick={() => {
                  setOtherText((t) => t || described.trim().slice(0, OTHER_MAX));
                  choose(other.id);
                }}
                className={`${pill} ${chosen === other.id ? pillOn : pillOff}`}
              >
                {other.name}
              </button>
            ) : null}
            <button type="button" aria-expanded={listOpen} data-part="type-more" onClick={() => setListOpen((v) => !v)} className="inline-flex min-h-11 items-center px-2 text-base font-semibold text-brand-text underline underline-offset-4">
              {listOpen ? words.quick.fewer : words.quick.more}
            </button>
          </div>
          {listOpen ? (
            <div className="mt-3 max-h-[45vh] overflow-y-auto rounded-lg border border-line p-3" data-part="type-list">
              <TypeTiles
                groups={groups}
                words={{ ...words.type, describeLabel: undefined }}
                name="type_list"
                otherId={otherId}
                askOther={false}
                initial={chosen}
                onChoose={(id) => {
                  choose(id);
                  setListOpen(false);
                }}
              />
            </div>
          ) : null}
          {otherId !== null && chosen === otherId ? (
            <div className="mt-3 flex flex-col" data-part="other-label">
              <label htmlFor="setup-other" className={authLabel}>
                {words.type.otherAsk}
              </label>
              <input id="setup-other" name="other_label" type="text" value={otherText} onChange={(e) => setOtherText(e.target.value)} required minLength={OTHER_MIN} maxLength={OTHER_MAX} autoComplete="off" className={authField} />
            </div>
          ) : null}
        </div>
      )}
      <label htmlFor="setup-business-name" className={authLabel}>
        {words.name}
      </label>
      <input id="setup-business-name" name="business_name" type="text" required maxLength={120} minLength={1} autoComplete="organization" className={authField} />
      <p className={authHint}>{words.nameHelp}</p>
      <fieldset className="mt-4">
        <legend className={authLabel}>{words.language}</legend>
        <div className="mt-1 flex flex-wrap gap-2">
          {LANGS.map((l) => (
            <label key={l} className={`${authChoice} min-h-11 rounded-full px-4`}>
              <input type="radio" name="language" value={l} defaultChecked={l === lang} className="sr-only" />
              {LANGUAGE_NAMES[l].native}
            </label>
          ))}
        </div>
      </fieldset>
      {error ? (
        <p role="alert" lang={error.english ? "en" : undefined} className={authAlert}>
          {error.text}
        </p>
      ) : null}
      {/* always in view: at the foot of the screen on a phone, under the form on a laptop (where the whole form fits) */}
      <div className="sticky bottom-0 -mx-6 mt-5 border-t border-line bg-surface px-6 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3 sm:static sm:mx-0 sm:border-0 sm:p-0" data-part="setup-continue">
        <button type="submit" disabled={pending} className={`${authSubmit} w-full`}>
          {words.submit}
        </button>
      </div>
    </form>
  );
}

export { OTHER_MAX, OTHER_MIN };
