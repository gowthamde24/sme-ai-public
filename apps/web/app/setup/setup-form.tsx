"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState, useTransition } from "react";

import { type TypeGroup, type TypeWords, OTHER_MAX, OTHER_MIN } from "@/components/v2/auth/TypeCombobox";
import { type QuickWords, TypeQuick } from "@/components/v2/auth/TypeQuick";
import { authAlert, authChoice, authField, authForm, authHint, authLabel, authSubmit } from "@/components/v2/auth/ui";
import { LANGS, LANGUAGE_NAMES, type Lang } from "@/i18n/lang";
import { LANG_COOKIE, readLang, serializePreference } from "@/i18n/preferences";
import type { CompleteSetupInput, CompleteSetupResult } from "@/lib/api/signup";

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
  quick: QuickWords;
  /** "Your business is ready.": above the one sentence that says why the free start was not given (`notice` of the action), with Continue */
  made?: string;
};

/** The chosen language becomes the one the app speaks (the same functional cookie the language control writes). */
function rememberLanguage(lang: Lang) {
  document.cookie = serializePreference(LANG_COOKIE, lang, window.location.protocol === "https:");
}

const pill = "inline-flex min-h-11 items-center rounded-md border border-edge bg-surface px-4 text-base font-semibold text-ink transition-colors hover:bg-surface-2";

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
  const [notice, setNotice] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const all = useMemo(() => groups.flatMap((g) => g.options), [groups]);
  const known = remembered !== null ? all.find((o) => o.id === remembered) : undefined;
  const [changing, setChanging] = useState(false);
  // the server could not list the kinds: the kind the account carries goes as it is (the database decides), and nothing is asked
  const listless = groups.length === 0;
  const [chosen, setChosen] = useState<string | null>(known ? known.id : listless ? remembered : null);
  const [otherText, setOtherText] = useState("");
  const showKnown = known !== undefined && !changing && words.known !== undefined && words.change !== undefined;

  if (notice !== null)
    return (
      <div className={authForm} data-part="setup-done">
        {words.made ? <p className="m-0 mt-2 text-base font-semibold text-ink">{words.made}</p> : null}
        <p role="status" className={authAlert} data-part="setup-free-start-refused">
          {notice}
        </p>
        <button type="button" className={`${authSubmit} mt-5 w-full`} onClick={() => router.push("/app")}>
          {words.submit}
        </button>
      </div>
    );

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
              // the business is made; the free start was not given: say why (one plain sentence) and let the person go on when they have read it
              if (result.notice) setNotice(result.notice);
              else router.push("/app");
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
          <button type="button" className={pill} onClick={() => setChanging(true)}>
            {words.change}
          </button>
        </div>
      ) : (
        <TypeQuick groups={groups} words={words.type} quick={words.quick} otherId={otherId} initial={chosen} otherText={otherText} onOtherText={setOtherText} onChange={setChosen} />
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
            <label key={l} className={`${authChoice} min-h-11 rounded-md px-4`}>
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
      {/* always in view: sticky at the foot of the screen on a phone and a laptop */}
      <div className="sticky bottom-0 -mx-6 mt-5 border-t border-line bg-surface px-6 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3 sm:-mx-8 sm:px-8" data-part="setup-continue">
        <button type="submit" disabled={pending} className={`${authSubmit} w-full`}>
          {words.submit}
        </button>
      </div>
    </form>
  );
}

export { OTHER_MAX, OTHER_MIN };
