"use client";

import Link from "next/link";
import * as React from "react";

import { LIVE_PHOTO_MAX_BYTES, LIVE_PHOTO_TYPES, type AccountType, type DocType, type KycStatus, type LivePhoto } from "@/lib/api/business-kyc";
import type { KycResult } from "@/lib/phone-kyc/source";

import { Tick } from "../ds/Tick";
import { btnMain, btnQuiet, fieldHelp, fieldInput } from "../ui";
import type { Say } from "../words";
import { formatRupeesShort } from "@/lib/money";
import { EXTRA_NUMBER_PAISE } from "@/lib/plan/plans-v2";
import { cityChoices } from "@/lib/phone-kyc/cities";
import { kycSentence, refusalSentence } from "./kyc-shared";
import { FieldError, RequiredField, describedBy } from "./kyc-field";
import { Seg } from "./steps";
import { API_FIELD, INDIAN_STATES, detailsProblems, fileProblem, gstProblem, holderProblem, panDobIso, panDobProblem, panProblem, reasonProblem, type DetailsInput, type Problem } from "@/lib/phone-kyc/rules";

export type VerifyActions = {
  status: () => Promise<KycStatus | null>;
  start: (type: AccountType) => Promise<KycResult>;
  details: (input: Record<string, unknown>) => Promise<KycResult>;
  pan: (panNumber: string, holderName: string, panDob?: string) => Promise<KycResult>;
  gst: (gstNumber: string) => Promise<KycResult>;
  aadhaar: () => Promise<KycResult<{ url: string }>>;
  submit: () => Promise<KycResult>;
  /** the state and the city of a complete PIN code (the form fills them in); absent or null = the person types them */
  /** "Stop and get my credits back" (the held first month is refunded and the unverified account is deleted); absent = no such button */
  cancel?: () => Promise<KycResult>;
  /** where the credits are added (the Billing page) */
  creditsHref?: string;
  pin?: (pin: string) => Promise<{ state: string | null; city: string | null; names?: string[] } | null>;
  /** the address that takes one document (multipart `type` + `file`); answers the same words as the actions */
  uploadUrl: string;
};
export type Fail = { error: string; reason?: string; missing?: string[]; fieldReasons?: Record<string, string>; needed?: string };
const DOC_TYPES_ALL: readonly DocType[] = ["pan", "aadhaar", "gst"];
const DOCS: Record<AccountType, readonly DocType[]> = { individual: ["pan", "aadhaar"], business: ["pan", "aadhaar", "gst"] };
const MAX_BYTES = 10 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "application/pdf"];


export type FlowProps = {
  /** how many times the phone service asked for the live photo (live_photo_needed): a new ask ends a local "being checked" */
  photoAsks?: number;
  /** a status read while a link is open (DigiLocker): the page takes it as the new status */
  refresh?: (s: KycStatus) => void; t: Say; status: KycStatus; actions: VerifyActions; prefill: { accountType?: AccountType; fullName?: string } | null; busy: boolean; run: (go: () => Promise<KycResult>) => Promise<KycStatus | null>; fail: Fail | null; setFail: (f: Fail | null) => void };

/** The real steps, one in hand at a time: the details, then each document (PAN, Aadhaar, and for a business the GST), then "Send for checking". */
export function Flow({ t, status, actions, prefill, busy, run, fail, setFail, refresh, photoAsks = 0 }: FlowProps) {
  // the type comes from the server, else from step 2 of this page or of "Get a phone number"; with neither (a reload, another tab) the person is asked again: never "Individual" by default (owner's real shop, 24 Dec 2026)
  const known: AccountType | null = status.accountType ?? prefill?.accountType ?? null;
  const [asked, setAsked] = React.useState<AccountType | null>(null);
  const account: AccountType | null = known ?? asked;
  const needs = DOCS[account ?? "individual"];
  const details = status.state === "created";
  // A document step is done when its document is in. For Aadhaar the DigiLocker check (`aadhaar_verified`) only OPENS the upload: the document still goes up, then "Send for checking", and only `verified` ends it (real run, 26 Nov 2026)
  // a PAN the phone service says does not match (name or date) is open again, even with its paper in and after a submit (C1's pan_check, 25 Dec 2026)
  const panMismatch = status.panCheck === "name_mismatch" || status.panCheck === "date_mismatch";
  const isDone = (d: DocType): boolean => status.steps[d] === true && !(d === "pan" && panMismatch);
  const next = needs.find((d) => !isDone(d)) ?? null;
  // "Change" (planner, 25 Dec 2026): the details are saved and nothing is verified yet (no document in, Aadhaar not checked): the type can be chosen again and the details are sent once more for the SAME account.
  // Nothing is deleted and no new Start is made (a new account at the phone service may refuse the same e-mail). A refusal keeps the account as it was, says why, and the form stays open.
  // not while the phone service's status could not be read (no steps and no step: review of #1778), when a document might already be in
  const statusRead = Object.keys(status.steps).length > 0 || status.step !== null;
  const canChange = status.state === "in_progress" && statusRead && status.accountType !== null && !DOC_TYPES_ALL.some(isDone) && status.aadhaarVerified !== true;
  const [changeTo, setChangeTo] = React.useState<AccountType | null>(null);
  // what was typed or chosen in a document step is kept here: an answer that opens another step first (a PAN mismatch while the GST is typed) loses nothing (review, 25 Dec 2026)
  const [drafts, setDrafts] = React.useState<Partial<Record<DocType, Draft>>>({});
  const changing = canChange && changeTo !== null;
  const editing = details || changing;
  const problem = fail ? (
    <div role={fail.reason === "photo_already_sent" ? "status" : "alert"} data-part="verify-error" data-error={fail.error}>
      {fail.fieldReasons && (!editing || Object.keys(fail.fieldReasons).some((f) => !API_FIELD[f])) ? (
        // while the details form is open its own fields say their words; a word for a field the form does not have is said here (never nothing)
        [...new Set(Object.entries(fail.fieldReasons).filter(([f]) => !editing || !API_FIELD[f]).map(([, w]) => problemText(t, reasonProblem(w))))].map((x) => <p key={x} className="m-0 text-[15px] text-ink">{x}</p>)
      ) : fail.fieldReasons ? null : changing && fail.error === "refused" && (fail.reason === "step_order" || fail.reason === "refused") ? (
        // the phone service refused the details sent again (a 422 reads as "finish the earlier step first", which is not what happened): the details were not accepted, the account stays as it was (review of #1778)
        <p className="m-0 text-[15px] text-ink">{t("pick.kyc.type.change.refused")}</p>
      ) : (
        <p className="m-0 text-[15px] text-ink">{kycSentence(t, fail.error, fail.reason)}</p>
      )}
      {fail.missing && fail.missing.length > 0 ? <p className="m-0 mt-1 text-[15px] text-ink">{t("pick.kyc.missing", { list: fail.missing.join(", ") })}</p> : null}
    </div>
  ) : null;
  return (
    <div className="mt-4 flex flex-col gap-5" data-part="verify-flow">
      {details && known === null ? (
        <div className="flex flex-col gap-2" data-part="ask-type">
          <p className="m-0 text-[15px] text-ink">{t("pick.kyc.type.again")}</p>
          <Seg label={t("pick.buy.type")} value={asked} options={[{ value: "individual", label: t("pick.buy.type.individual") }, { value: "business", label: t("pick.buy.type.business") }]} onChange={setAsked} disabled={busy} />
        </div>
      ) : null}
      {details && account !== null ? <Details t={t} account={account} prefill={prefill} busy={busy} server={fail?.fieldReasons ?? null} lookup={actions.pin} onSave={(input) => void run(() => actions.details(input))} /> : null}
      {canChange && !changing && status.accountType ? (
        <p data-part="type-saved" className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-[15px] text-ink">
          <span>
            {t("pick.buy.type")}: <b>{t(`pick.buy.type.${status.accountType}`)}</b>
          </span>
          <button type="button" data-part="type-change" disabled={busy} onClick={() => (setFail(null), setChangeTo(status.accountType))} className="inline-flex min-h-11 items-center font-semibold text-ink underline underline-offset-4">
            {t("pick.kyc.type.change")}
          </button>
        </p>
      ) : null}
      {canChange && changeTo !== null ? (
        <div className="flex flex-col gap-4" data-part="type-changing">
          <p className="m-0 text-[15px] text-muted">{t("pick.kyc.type.change.note")}</p>
          <Seg label={t("pick.buy.type")} value={changeTo} options={[{ value: "individual", label: t("pick.buy.type.individual") }, { value: "business", label: t("pick.buy.type.business") }]} onChange={setChangeTo} disabled={busy} />
          <Details key="change" t={t} account={changeTo} prefill={prefill} busy={busy} server={fail?.fieldReasons ?? null} lookup={actions.pin} onSave={(input) => void run(() => actions.details(input)).then((s) => (s ? setChangeTo(null) : undefined))} />
          <div>
            <button type="button" data-part="type-keep" disabled={busy} onClick={() => (setFail(null), setChangeTo(null))} className={btnQuiet}>
              {t("pick.kyc.type.keep")}
            </button>
          </div>
        </div>
      ) : null}
      {!editing ? (
        <ul className="m-0 flex list-none flex-col p-0">
          {needs.map((d) => {
            const done = isDone(d);
            return (
              <li key={d} data-doc={d} data-done={done ? "" : undefined} className="flex flex-col gap-3 border-b border-line py-4 first:border-t first:border-t-ink">
                <div className="flex items-center justify-between gap-3">
                  <b className="text-base text-ink">{t(`pick.kyc.doc.${d}`)}</b>
                  <span className="text-sm text-muted">{done ? t("pick.kyc.uploaded") : d === next ? t("pick.kyc.chip.waiting") : ""}</span>
                </div>
                {d === "pan" && panMismatch ? (
                  <p role="alert" data-part="pan-check" data-check={status.panCheck} className="m-0 text-[15px] font-semibold text-ink">
                    {t(status.panCheck === "date_mismatch" ? "pick.kyc.err.pan_dob_mismatch" : "pick.kyc.err.pan_mismatch")}
                  </p>
                ) : null}
                {d === "pan" && status.panCheck === "checking" && done ? (
                  <p role="status" data-part="pan-check" data-check="checking" className="m-0 text-[15px] text-muted">
                    {t("pick.kyc.pan.checking")}
                  </p>
                ) : null}
                {d === next ? <DocStep key={d} t={t} doc={d} draft={drafts[d]} onDraft={(x) => setDrafts((all) => ({ ...all, [d]: { ...all[d], ...x } }))} account={account} canChange={canChange} prefill={prefill} actions={actions} busy={busy} run={run} setFail={setFail} refresh={refresh} aadhaarChecked={status.aadhaarVerified === true} /> : null}
              </li>
            );
          })}
        </ul>
      ) : null}
      {status.livePhoto && next === null && !editing ? <LivePhotoStep t={t} photo={status.livePhoto} asks={photoAsks} uploadUrl={actions.uploadUrl} busy={busy} run={run} /> : null}
      {problem}
      {!editing && next === null ? (
        <div>
          <button type="button" data-part="submit" disabled={busy} onClick={() => void run(actions.submit)} className={btnMain}>
            {t("pick.kyc.submit")}
          </button>
        </div>
      ) : null}
      <p className={`${fieldHelp} m-0`}>{t("pick.kyc.kept")}</p>
    </div>
  );
}

const problemText = (t: Say, p: Problem | null | undefined): string | null => (p ? t(`pick.kyc.e.${p}` as "pick.kyc.e.required") : null);

/** The details of the business's account. Every field is mandatory (owner, 26 Nov 2026): "Required" beside each label, a plain sentence under a field once it was touched or the form was sent, "Save and continue" off until all is valid; what was typed stays when a message shows. */
function Details({ t, account, prefill, busy, server, lookup, onSave }: { t: Say; account: AccountType; prefill: FlowProps["prefill"]; busy: boolean; server: Record<string, string> | null; lookup?: VerifyActions["pin"]; onSave: (input: Record<string, unknown>) => void }) {
  const [v, setV] = React.useState<DetailsInput>({ businessName: "", fullName: prefill?.fullName ?? "", phone: "", billingAddress: "", city: "", state: "", pincode: "", terms: false });
  const [touched, setTouched] = React.useState<Partial<Record<keyof DetailsInput, boolean>>>({});
  const [sent, setSent] = React.useState(false);
  // a complete PIN fills the state and the city (the person can correct them; a field the person typed in is never overwritten)
  const typed = React.useRef<{ state?: boolean; city?: boolean }>({});
  const [pinNote, setPinNote] = React.useState<"looking" | "filled" | "none" | null>(null);
  const pinAsked = React.useRef(0);
  // asked when the 6th digit is typed (not in an effect); an older answer that arrives late is dropped
  const onPin = (value: string) => {
    const mine = ++pinAsked.current;
    if (!lookup || !/^[1-9][0-9]{5}$/.test(value)) return setPinNote(null);
    setPinNote("looking");
    void lookup(value).then((found) => {
      if (mine !== pinAsked.current) return;
      if (!found) return setPinNote("none");
      setV((x) => ({ ...x, state: typed.current.state || !found.state ? x.state : found.state, city: typed.current.city || !found.city ? x.city : found.city }));
      setPinNames({ district: found.city, names: found.names ?? [] });
      setPinNote(found.state || found.city ? "filled" : null);
    }, () => (mine === pinAsked.current ? setPinNote("none") : undefined));
  };
  // the city as a pick list (owner, 25 Dec 2026): the PIN's own names, then the state's districts; "My city is not here" opens the free field; a city the phone service refused opens the list again, with what was typed kept
  const [pinNames, setPinNames] = React.useState<{ district: string | null; names: readonly string[] } | null>(null);
  // "My city is not here" holds for the answer of the server at that moment: a NEW refusal of the city opens the list again; after it the button opens the free field again (review, 25 Dec 2026)
  const [freeFor, setFreeFor] = React.useState<Record<string, string> | null | undefined>(undefined);
  const freeCity = freeFor !== undefined && freeFor === server;
  const setFreeCity = (on: boolean) => setFreeFor(on ? server : undefined);
  const cities = cityChoices(v.state, pinNames);
  const problems = detailsProblems(v, account === "business");
  const valid = Object.keys(problems).length === 0;
  // the API's own word for a bad field (a `422 kyc_fields_invalid`) is said with the same sentence as the screen's check, until that field is changed
  const [edited, setEdited] = React.useState<Partial<Record<keyof DetailsInput, boolean>>>({});
  const fromServer = (k: keyof DetailsInput): string | null => {
    const word = server ? Object.entries(server).find(([field]) => API_FIELD[field] === k)?.[1] : undefined;
    return word && !edited[k] ? problemText(t, reasonProblem(word)) : null;
  };
  // letters of another script are said at once, before anything is sent (owner, 25 Dec 2026); the other sentences once the field was left or the form sent
  const shown = (k: keyof DetailsInput): string | null => (touched[k] || sent || problems[k] === "latin" ? problemText(t, problems[k]) : null) ?? fromServer(k);
  const cityRefused = !edited.city && !!server && Object.entries(server).some(([field, word]) => API_FIELD[field] === "city" && word === "city_not_found");
  // a city the person typed that is not on the list keeps the free field (it is never hidden behind a list); after a refusal the typed name stays visible at the top of the list
  const onList = v.city === "" || cities.options.includes(v.city);
  const cityList = cities.options.length > 0 && !freeCity && (onList || cityRefused);
  const cityOptions = cityRefused && !onList ? [v.city, ...cities.options] : cities.options;
  const set = (k: keyof DetailsInput) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => (setEdited((x) => ({ ...x, [k]: true })), setV((x) => ({ ...x, [k]: e.target.value })));
  const touch = (k: keyof DetailsInput) => () => setTouched((x) => ({ ...x, [k]: true }));
  const ctl = (k: keyof DetailsInput, id: string) => ({ id, required: true, "aria-required": true as const, "aria-invalid": shown(k) ? true : undefined, "aria-describedby": describedBy(id, shown(k)), onBlur: touch(k), className: fieldInput });
  return (
    <form
      data-part="details"
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        setSent(true);
        if (!valid) return;
        setEdited({}); // a word the API sends back now is about THIS save; it goes away when that field is changed
        onSave({ accountType: account, businessName: v.businessName.trim(), fullName: v.fullName.trim(), phone: v.phone.trim(), billingAddress: v.billingAddress.trim(), city: v.city.trim(), state: v.state, pincode: v.pincode.trim(), acceptTerms: v.terms });
      }}
    >
      {account === "business" ? (
        <RequiredField t={t} id="kyc-biz" label={t("pick.kyc.f.business")} hint={t("pick.kyc.f.latin.card")} error={shown("businessName")}>
          <input {...ctl("businessName", "kyc-biz")} type="text" maxLength={120} value={v.businessName} onChange={set("businessName")} />
        </RequiredField>
      ) : null}
      <div className="grid grid-cols-1 gap-4 min-[560px]:grid-cols-2">
        <RequiredField t={t} id="kyc-name" label={t("pick.buy.name")} hint={account === "business" ? undefined : t("pick.kyc.f.latin.card")} error={shown("fullName")}>
          <input {...ctl("fullName", "kyc-name")} type="text" autoComplete="name" maxLength={120} value={v.fullName} onChange={set("fullName")} />
        </RequiredField>
        <RequiredField t={t} id="kyc-phone" label={t("pick.kyc.f.phone")} hint={t("pick.kyc.f.phone.hint")} error={shown("phone")}>
          <input {...ctl("phone", "kyc-phone")} type="tel" autoComplete="tel" inputMode="tel" maxLength={18} value={v.phone} onChange={set("phone")} />
        </RequiredField>
      </div>
      <RequiredField t={t} id="kyc-addr" label={t("pick.kyc.f.address")} hint={t("pick.kyc.f.latin.certificate")} error={shown("billingAddress")}>
        <input {...ctl("billingAddress", "kyc-addr")} type="text" autoComplete="street-address" maxLength={300} value={v.billingAddress} onChange={set("billingAddress")} />
      </RequiredField>
      <div className="grid grid-cols-1 gap-4 min-[560px]:grid-cols-3">
        <RequiredField t={t} id="kyc-city" label={t("pick.kyc.f.city")} hint={t("pick.kyc.f.city.hint")} error={shown("city")}>
          {cityList ? (
            <select
              {...ctl("city", "kyc-city")}
              data-part="city-list"
              value={cityOptions.includes(v.city) ? v.city : ""}
              onChange={(e) => {
                typed.current.city = true;
                if (e.target.value === "__other") return setFreeCity(true);
                setFreeCity(false);
                set("city")(e);
              }}
            >
              <option value="">{t("pick.kyc.f.city.choose")}</option>
              {cityOptions.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
              <option value="__other">{t("pick.kyc.f.city.other")}</option>
            </select>
          ) : (
            <input {...ctl("city", "kyc-city")} type="text" autoComplete="address-level2" maxLength={60} value={v.city} onChange={(e) => ((typed.current.city = true), set("city")(e))} />
          )}
        </RequiredField>
        <RequiredField t={t} id="kyc-state" label={t("pick.kyc.f.state")} error={shown("state")}>
          <select {...ctl("state", "kyc-state")} autoComplete="address-level1" value={v.state} onChange={(e) => ((typed.current.state = true), set("state")(e))}>
            <option value="">{t("pick.kyc.f.state.choose")}</option>
            {INDIAN_STATES.map((x) => (
              <option key={x} value={x}>
                {x}
              </option>
            ))}
          </select>
        </RequiredField>
        <RequiredField t={t} id="kyc-pin" label={t("pick.kyc.f.pin")} hint={pinNote === "looking" ? t("pick.kyc.pin.looking") : pinNote === "filled" ? t("pick.kyc.pin.filled") : pinNote === "none" ? t("pick.kyc.pin.none") : undefined} error={shown("pincode")}>
          <input {...ctl("pincode", "kyc-pin")} type="text" inputMode="numeric" autoComplete="postal-code" maxLength={6} value={v.pincode} onChange={(e) => { const digits = e.target.value.replace(/\D/g, ""); setEdited((x) => ({ ...x, pincode: true })); setV((x) => ({ ...x, pincode: digits })); onPin(digits); }} />
        </RequiredField>
      </div>
      <div className="border-t border-ink">
        <Tick id="kyc-terms" checked={v.terms} required aria-required="true" onChange={(e) => (setV((x) => ({ ...x, terms: e.target.checked })), touch("terms")())} label={`${t("pick.kyc.f.terms")} (${t("pick.kyc.req")})`} />
        {shown("terms") ? <FieldError id="kyc-terms-err" text={shown("terms") as string} /> : null}
      </div>
      <div>
        <button type="submit" data-part="save-details" disabled={busy || !valid} className={btnMain}>
          {t("pick.kyc.save")}
        </button>
      </div>
    </form>
  );
}

type Draft = { number?: string; file?: File | null };
function DocStep({ t, doc, draft, onDraft, account = null, canChange = false, prefill, actions, busy, run, setFail, refresh, aadhaarChecked = false }: { t: Say; doc: DocType; draft?: Draft; onDraft?: (x: Draft) => void; account?: AccountType | null; canChange?: boolean; prefill: FlowProps["prefill"]; actions: VerifyActions; busy: boolean; run: FlowProps["run"]; setFail: FlowProps["setFail"]; refresh?: FlowProps["refresh"]; aadhaarChecked?: boolean }) {
  const [number, setNumberHere] = React.useState(draft?.number ?? "");
  const setNumber = (v: string) => (setNumberHere(v), onDraft?.({ number: v }));
  const [holder, setHolder] = React.useState(prefill?.fullName ?? "");
  const [link, setLink] = React.useState<string | null>(null);
  const [file, setFileHere] = React.useState<File | null>(draft?.file ?? null);
  const setFile = (f: File | null) => (setFileHere(f), onDraft?.({ file: f }));
  // a file kept from before (the step was drawn again) is never sent unseen: its name is said with "choose another" (review, 25 Dec 2026)
  const [keptFile, setKeptFile] = React.useState(Boolean(draft?.file));
  const [fileBox, setFileBox] = React.useState(0);
  const [sending, setSending] = React.useState(false);
  // Aadhaar (DigiLocker): the result reaches the phone service only if the redirect after "Allow" completes, so the person is told to stay, the status is read every 7 seconds while the link is open, and when the person is back (or about 2 minutes passed) and it is still not done the check can be started again (a new link; nothing is lost or charged)
  const [openedAt, setOpenedAt] = React.useState<number | null>(null);
  const [back, setBack] = React.useState(false);
  const [waited, setWaited] = React.useState(false);
  const [seen, setSeen] = React.useState<{ number?: boolean; holder?: boolean; file?: boolean; dob?: boolean }>({});
  // the PAN that was refused, when the account is a person's and that PAN's 4th letter is not P (a firm's, a company's, a trust's): the person is told it is a business PAN
  const [businessPan, setBusinessPan] = React.useState<string | null>(null);
  const numberProblem = doc === "gst" ? gstProblem(number) : doc === "pan" ? panProblem(number) : null;
  const holderBad = doc === "pan" ? holderProblem(holder) : null;
  // the date on the PAN card (VoiceLink, 25 Dec 2026): day, month, year as three short boxes (an old date is quick to type; no calendar a phone may fill with today)
  const [dob, setDob] = React.useState({ day: "", month: "", year: "" });
  const dobBad = doc === "pan" ? panDobProblem(dob.day, dob.month, dob.year) : null;
  const fileBad = fileProblem(file);

  React.useEffect(() => {
    if (doc !== "aadhaar" || openedAt === null || aadhaarChecked) return;
    const poll = setInterval(() => void actions.status().then((s) => (s ? refresh?.(s) : undefined)), 7000);
    const wait = setTimeout(() => setWaited(true), 120_000);
    const visible = () => document.visibilityState === "visible" && setBack(true);
    document.addEventListener("visibilitychange", visible);
    return () => {
      clearInterval(poll);
      clearTimeout(wait);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [doc, openedAt, actions, refresh, aadhaarChecked]);

  async function upload(): Promise<KycStatus | null> {
    if (!file) return null;
    if (file.size > MAX_BYTES) return (setFail({ error: "refused", reason: "file_too_big" }), null);
    if (!TYPES.includes(file.type)) return (setFail({ error: "refused", reason: "file_unreadable" }), null);
    return run(async () => {
      const form = new FormData();
      form.set("type", doc);
      form.set("file", file);
      try {
        const res = await fetch(actions.uploadUrl, { method: "POST", body: form, credentials: "same-origin", cache: "no-store" });
        const json = (await res.json().catch(() => null)) as KycResult | null;
        return json && typeof json === "object" && "ok" in json ? json : { ok: false, error: "down" };
      } catch {
        return { ok: false, error: "down" };
      }
    });
  }
  async function send() {
    setSending(true);
    setFail(null);
    // PAN and GST: the number is checked first, then the file goes; Aadhaar: the file goes once the link was opened
    if (doc === "pan") {
      setBusinessPan(null);
      let refused = false;
      const sent = await run(async () => {
        const r = await actions.pan(number, holder, panDobIso(dob.day, dob.month, dob.year) ?? undefined);
        refused = !r.ok && r.error === "refused" && (r.reason === "refused" || r.reason === "pan_invalid" || r.reason === "pan_not_accepted"); // not a name that does not match: that has its own sentence
        return r;
      });
      if (sent === null) {
        if (refused && account === "individual" && /^[A-Z]{3}[A-OQ-Z][A-Z][0-9]{4}[A-Z]$/.test(number)) setBusinessPan(number);
        return setSending(false);
      }
    } else if (doc === "gst") {
      if ((await run(() => actions.gst(number))) === null) return setSending(false);
    }
    // once the step went through, what was kept for it is cleared: a step drawn again later starts empty (review, 25 Dec 2026)
    if ((await upload()) !== null) {
      onDraft?.({ number: "", file: null });
      // the same step may be opened again by the server (a PAN mismatch): it starts with no number and no picture, and the file box is a new one
      setNumberHere("");
      setFileHere(null);
      setKeptFile(false);
      setFileBox((n) => n + 1);
    }
    setSending(false);
  }
  const fileError = seen.file ? problemText(t, fileBad) : null;
  const fileField = (
    <RequiredField t={t} id={`kyc-file-${doc}`} label={t(`pick.kyc.doc.${doc}.file`)} hint={t("pick.kyc.file.hint")} error={fileError}>
      <input key={fileBox} id={`kyc-file-${doc}`} type="file" required aria-required="true" aria-invalid={fileError ? true : undefined} aria-describedby={describedBy(`kyc-file-${doc}`, fileError)} accept="image/jpeg,image/png,application/pdf" onChange={(e) => (setKeptFile(false), setFile(e.target.files?.[0] ?? null), setSeen((x) => ({ ...x, file: true })))} className="min-h-12 w-full rounded-lg border border-edge bg-surface px-3 py-2.5 text-base text-ink" />
      {keptFile && file ? (
        <p data-part="kept-file" className="m-0 mt-1.5 text-[15px] text-ink">
          {t("pick.kyc.file.kept", { name: file.name })}
        </p>
      ) : null}
    </RequiredField>
  );
  const disabled = busy || sending;
  async function getLink() {
    setFail(null);
    // a lost connection is a refusal like any other (it never leaves the page stuck; review, 25 Dec 2026)
    const r = await actions.aadhaar().catch((): KycResult<{ url: string }> => ({ ok: false, error: "down" }));
    if (!r.ok) return setFail({ error: r.error, reason: r.reason });
    setLink(r.data.url);
    setOpenedAt(Date.now());
    setBack(false);
    setWaited(false);
  }
  if (doc === "aadhaar") {
    return (
      <div className="flex flex-col gap-4" data-part="doc-aadhaar">
        <p className="m-0 text-[15px] text-muted">{t("pick.kyc.aadhaar.body")}</p>
        {aadhaarChecked ? (
          <p role="status" data-part="aadhaar-checked" className="m-0 text-[15px] font-semibold text-ink">{t("pick.kyc.aadhaar.checked")}</p>
        ) : link ? (
          <div className="flex flex-col gap-2" data-part="digilocker">
            <a href={link} target="_blank" rel="noopener noreferrer" className="break-all text-[15px] font-semibold text-ink underline underline-offset-4">
              {t("pick.kyc.aadhaar.open")}
            </a>
            <p className="m-0 text-[15px] text-ink" data-part="aadhaar-stay">{t("pick.kyc.aadhaar.stay")}</p>
            <button type="button" onClick={() => void navigator.clipboard?.writeText(link)} className={`${btnQuiet} w-fit`}>
              {t("pick.kyc.aadhaar.copy")}
            </button>
            {back || waited ? (
              <p className="m-0 flex flex-col items-start gap-1">
                <span className="text-[15px] text-muted">{t("pick.kyc.aadhaar.pending")}</span>
                <button type="button" data-part="aadhaar-again" disabled={disabled} onClick={() => void getLink()} className={btnQuiet}>
                  {t("pick.kyc.aadhaar.again")}
                </button>
              </p>
            ) : null}
          </div>
        ) : (
          <div>
            <button type="button" data-part="get-link" disabled={disabled} onClick={() => void getLink()} className={btnQuiet}>
              {t("pick.kyc.aadhaar.get")}
            </button>
          </div>
        )}
        {aadhaarChecked ? (
          <>
            {fileField}
            <div>
              <button type="button" data-part="send-doc" disabled={disabled || fileBad !== null} onClick={() => void send()} className={btnMain}>
                {t("pick.kyc.send")}
              </button>
            </div>
          </>
        ) : null}
      </div>
    );
  }
  const numError = seen.number ? problemText(t, numberProblem) : null;
  const holderError = seen.holder || holderBad === "latin" ? problemText(t, holderBad) : null;
  const dobError = seen.dob ? problemText(t, dobBad) : null;
  const filled = numberProblem === null && holderBad === null && dobBad === null;
  const dobBox = (part: "day" | "month" | "year", max: number) => (
    <input
      id={`kyc-dob-${part}`}
      type="text"
      inputMode="numeric"
      pattern="[0-9]*"
      autoComplete="off"
      required
      aria-required="true"
      aria-label={t(`pick.kyc.f.dob.${part}`)}
      aria-invalid={dobError ? true : undefined}
      aria-describedby={["kyc-dob-hint", describedBy("kyc-dob", dobError)].filter(Boolean).join(" ")}
      maxLength={max}
      placeholder={t(`pick.kyc.f.dob.${part}.ph`)}
      value={dob[part]}
      onChange={(e) => setDob((x) => ({ ...x, [part]: e.target.value.replace(/\D/g, "").slice(0, max) }))}
      onBlur={() => part === "year" && setSeen((x) => ({ ...x, dob: true }))}
      className={`${fieldInput} ${max === 4 ? "w-32" : "w-24"} text-center`}
    />
  );
  return (
    <div className="flex flex-col gap-4" data-part={`doc-${doc}`}>
      <div className="grid grid-cols-1 gap-4 min-[560px]:grid-cols-2">
        <RequiredField t={t} id={`kyc-num-${doc}`} label={t(doc === "pan" ? "pick.kyc.f.pan" : "pick.kyc.f.gst")} hint={doc === "gst" ? t("pick.kyc.f.gst.hint") : t("pick.kyc.f.pan.hint")} error={numError}>
          <input id={`kyc-num-${doc}`} type="text" required aria-required="true" aria-invalid={numError ? true : undefined} aria-describedby={describedBy(`kyc-num-${doc}`, numError)} onBlur={() => setSeen((x) => ({ ...x, number: true }))} autoCapitalize="characters" autoComplete="off" maxLength={doc === "pan" ? 10 : 15} value={number} onChange={(e) => setNumber(e.target.value.replace(/\s/g, "").toUpperCase())} className={fieldInput} />
        </RequiredField>
        {doc === "pan" ? (
          <RequiredField t={t} id="kyc-holder" label={t("pick.kyc.f.holder")} hint={t("pick.kyc.f.holder.hint")} error={holderError}>
            <input id="kyc-holder" type="text" required aria-required="true" aria-invalid={holderError ? true : undefined} aria-describedby={describedBy("kyc-holder", holderError)} onBlur={() => setSeen((x) => ({ ...x, holder: true }))} autoComplete="off" maxLength={120} value={holder} onChange={(e) => setHolder(e.target.value)} className={fieldInput} />
          </RequiredField>
        ) : null}
      </div>
      {doc === "pan" ? (
        <fieldset data-part="pan-dob" className="m-0 flex min-w-0 flex-col gap-1.5 border-0 p-0">
          <legend className="mb-1.5 p-0 text-[15px] font-semibold text-ink">
            {t(account === "business" ? "pick.kyc.f.dob.business" : "pick.kyc.f.dob")} <span className="font-normal text-muted">· {t("pick.kyc.req")}</span>
          </legend>
          <p id="kyc-dob-hint" className={`${fieldHelp} m-0`}>{t("pick.kyc.f.dob.hint")}</p>
          <div className="flex items-center gap-2">
            {dobBox("day", 2)}
            <span aria-hidden="true" className="text-muted">/</span>
            {dobBox("month", 2)}
            <span aria-hidden="true" className="text-muted">/</span>
            {dobBox("year", 4)}
          </div>
          {dobError ? <FieldError id="kyc-dob-err" text={dobError} /> : null}
        </fieldset>
      ) : null}
      {fileField}
      {businessPan !== null && businessPan === number ? (
        <p data-part="pan-business" className="m-0 text-[15px] font-semibold text-ink">
          {t(canChange ? "pick.kyc.pan.business" : "pick.kyc.pan.business.help", { change: t("pick.kyc.type.change"), business: t("pick.buy.type.business") })}
        </p>
      ) : null}
      <div>
        <button type="button" data-part="send-doc" disabled={disabled || !filled || fileBad !== null} onClick={() => void send()} className={btnMain}>
          {t("pick.kyc.send")}
        </button>
      </div>
    </div>
  );
}

/**
 * Step 3 of "Get a phone number", "Verify now" (owner, 26 Nov 2026): the same verification as the Verify-your-business page, drawn inside the step: Start verification, the details, PAN, Aadhaar (the link opens on the person's own phone: it is
 * them, not us, who confirm it), the GST papers for a business, "Send for checking", then the status, asked again every ten seconds while it is checked. It never reloads the page (a reload would swap this page for the verification page);
 * the parent hears each state through `onState` and goes on when it is `verified`.
 */
export function KycInline({ t, status: first, actions, canEdit, account, fullName, onState, onStatus }: { t: Say; status: KycStatus; actions: VerifyActions; canEdit: boolean; account: AccountType; fullName: string; onState: (state: KycStatus["state"]) => void; /** the whole status as it is now (the buy step says whether the first month is already held) */ onStatus?: (s: KycStatus) => void }) {
  const [status, setStatus] = React.useState(first);
  const [busy, setBusy] = React.useState(false);
  const [fail, setFail] = React.useState<Fail | null>(null);
  const prefill = React.useMemo(() => ({ accountType: account, fullName }), [account, fullName]);
  const [photoAsks, setPhotoAsks] = React.useState(0);
  // every step sent counts twice (start and end): a status read asked for before the last step ended is dropped, so an old answer never brings back a form already done (review, 25 Dec 2026)
  const runs = React.useRef(0);
  React.useEffect(() => onState(status.state), [status.state, onState]);
  React.useEffect(() => onStatus?.(status), [status, onStatus]);
  // the step is drawn again after Back then Continue: the status the page was drawn with may be old (review, 25 Dec 2026: it showed "not started" after a Start), so it is read once when the step opens
  React.useEffect(() => {
    let live = true;
    // the same counter as the polls: a slow first answer never puts back an older state (created -> "Start verification") after a step went through
    const at = runs.current;
    void actions.status().then((s) => (live && s && runs.current === at ? setStatus(s) : undefined), () => undefined);
    return () => {
      live = false;
    };
  }, [actions]);
  const run = async (go: () => Promise<KycResult>) => {
    runs.current += 1;
    setBusy(true);
    setFail(null);
    // a lost connection: busy clears, what was typed stays, the sentence says try again; a step that throws at once never leaves the buttons blocked (try/finally)
    let r: KycResult;
    try {
      r = await go();
    } catch {
      r = { ok: false, error: "down" };
    } finally {
      runs.current += 1;
      setBusy(false);
    }
    if (!r.ok) {
      if (r.reason === "live_photo_needed") setPhotoAsks((n) => n + 1);
      setFail({ error: r.error, reason: r.reason, missing: r.missing, fieldReasons: r.fieldReasons, needed: r.needed });
      return null;
    }
    setStatus(r.data);
    return r.data;
  };
  React.useEffect(() => {
    // also while the papers are being filled in (in_progress), as the verification page does: a photo refused or a PAN that does not match is seen without a reload (review, 25 Dec 2026)
    if (status.state !== "submitted" && status.state !== "waiting_for_line" && status.state !== "in_progress") return;
    const id = setInterval(() => {
      const at = runs.current;
      if (at % 2 === 1) return; // a step is being sent
      void actions.status().then((s) => (s && runs.current === at ? setStatus((was) => (JSON.stringify(was) === JSON.stringify(s) ? was : s)) : undefined), () => undefined);
    }, status.state === "submitted" ? 10_000 : status.state === "in_progress" ? 30_000 : 15_000);
    return () => clearInterval(id);
  }, [status.state, actions]);
  const state = status.state;
  const chip = state === "verified" ? "done" : state === "submitted" || state === "waiting_for_line" ? "checking" : state === "stuck" ? "stuck" : "waiting";
  if (!canEdit) return <p className="m-0 text-[15px] text-muted">{t("pick.err.forbidden")}</p>;
  return (
    <div className="flex flex-col gap-4" data-part="verify-inline" data-state={state}>
      {state === "not_started" ? (
        <div className="flex flex-col gap-3">
          {/* nothing is held (the API's hold_paise is 0): the sentence without the hold */}
          <p className="m-0 text-[15px] text-muted">{status.holdPaise === 0 ? t("pick.buy.s3.now.start.free") : t("pick.buy.s3.now.start", { price: formatRupeesShort(EXTRA_NUMBER_PAISE) })}</p>
          {/* too few credits: the sentence and Add credits, and Start stays under it (a top-up made elsewhere is not read again here; the server's 402 still refuses; review of #1713) */}
          {holdShort(status) !== null ? <HoldShort t={t} holdPaise={holdShort(status) as number} href={actions.creditsHref} /> : null}
          <div>
            <button type="button" data-part="start-inline" disabled={busy} onClick={() => void run(() => actions.start(account))} className={btnMain}>
              {t("pick.kyc.start")}
            </button>
          </div>
          {fail?.error === "credits_needed" ? <CreditsNeeded t={t} needed={fail.needed} href={actions.creditsHref} /> : fail ? <Refusal t={t} fail={fail} /> : null}
          {/* after "Stop and get my credits back": the money that went back is said */}
          <ReserveNote t={t} status={status} canEdit={canEdit} busy={busy} />
        </div>
      ) : null}
      {state !== "not_started" ? <ReserveNote t={t} status={status} canEdit={canEdit} busy={busy} onCancel={actions.cancel ? () => void run(actions.cancel as () => Promise<KycResult>) : undefined} /> : null}
      {state === "created" || state === "in_progress" ? <Flow t={t} status={withPhoto(status, photoAsks > 0)} photoAsks={photoAsks} actions={actions} prefill={prefill} busy={busy} run={run} fail={fail} setFail={setFail} refresh={setStatus} /> : null}
      {state === "waiting_for_line" ? (
        <p role="status" data-part="waiting-line" className="m-0 text-[15px] text-muted">
          {t("pick.kyc.waiting")}
        </p>
      ) : null}
      {state === "submitted" ? (
        <p role="status" className="m-0 text-[15px] text-muted">
          {t("pick.kyc.s4.checking")}
        </p>
      ) : null}
      {state === "stuck" ? (
        <p role="status" data-part="stuck" className="m-0 text-[15px] text-ink">
          {t("pick.kyc.err.stuck")}
        </p>
      ) : null}
      {state === "verified" ? (
        <p role="status" data-part="inline-verified" className="m-0 text-[15px] font-semibold text-ink">
          {t("pick.buy.s3.now.done")}
        </p>
      ) : null}
      {state !== "not_started" ? (
        <p data-part="verify-chip" data-chip={chip} className="m-0 inline-flex items-center gap-2 text-sm font-semibold text-ink">
          <span aria-hidden="true" className={`size-2 rounded-full ${chip === "done" ? "bg-green-text" : chip === "waiting" ? "bg-brand-text" : "bg-muted"}`} />
          {t(`pick.kyc.chip.${chip}`)}
        </p>
      ) : null}
    </div>
  );
}

/** The hold the balance does not cover (app audit item 13; C1's #1709): the API's own amount, only when it says `can_afford: false` and sends the amount; otherwise null (no sentence). */
export const holdShort = (s: KycStatus): number | null => (s.canAfford === false && typeof s.holdPaise === "number" && s.holdPaise > 0 ? s.holdPaise : null);

/** Over Start when the API says the hold will not fit (it would answer 402 credits_needed): "You need ₹499 in credits first" and Add credits; Start stays under it. The amount is the API's `hold_paise`, written down. */
export function HoldShort({ t, holdPaise, href }: { t: Say; holdPaise: number; href?: string }) {
  return (
    <div role="status" data-part="hold-short" className="flex flex-col gap-2">
      <p className="m-0 text-[15px] text-ink">{t("pick.kyc.hold.short", { hold: formatRupeesShort(holdPaise) })}</p>
      {href ? (
        <p className="m-0">
          <Link href={href} prefetch={false} data-part="hold-add" className="inline-flex min-h-11 items-center text-[15px] font-semibold text-ink underline underline-offset-4">
            {t("pick.kyc.credits.add")}
          </Link>
        </p>
      ) : null}
    </div>
  );
}

/** The money step (C1, business-kyc.md): too little credit is not an error screen but one sentence and "Add credits"; nothing was created. */
export function CreditsNeeded({ t, needed, href }: { t: Say; needed?: string; href?: string }) {
  return (
    <div role="status" data-part="credits-needed" className="flex flex-col gap-2">
      <p className="m-0 text-[15px] text-ink">{t("pick.kyc.credits.needed", { needed: needed ?? formatRupeesShort(EXTRA_NUMBER_PAISE) })}</p>
      {href ? (
        <p className="m-0">
          <Link href={href} prefetch={false} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-ink underline underline-offset-4">
            {t("pick.kyc.credits.add")}
          </Link>
        </p>
      ) : null}
    </div>
  );
}

/** The held first month of the number: what is held and that it comes back, with "Stop and get my credits back" (asks once). Nothing is drawn when nothing is held or refunded. */
/** The status with the live photo step offered (state none) when the phone service asked for it (live_photo_needed) but the status names no live photo. */
export const withPhoto = (s: KycStatus, asked: boolean): KycStatus => (asked && !s.livePhoto ? { ...s, livePhoto: { state: "none", reason: null } } : s);

/** One refusal in one plain sentence (`role="alert"`); "the photo is already sent" is not a fault and is said as a status. */
export function Refusal({ t, fail }: { t: Say; fail: Fail }) {
  return (
    <p role={fail.reason === "photo_already_sent" ? "status" : "alert"} data-part="verify-error" data-error={fail.error} className="m-0 text-[15px] text-ink">
      {kycSentence(t, fail.error, fail.reason)}
    </p>
  );
}

export function ReserveNote({ t, status, canEdit, busy, onCancel }: { t: Say; status: KycStatus; canEdit: boolean; busy: boolean; onCancel?: () => void }) {
  const [asking, setAsking] = React.useState(false);
  const r = status.reserve;
  if (!r || (r.state !== "held" && r.state !== "refunded")) return null;
  // nothing was held (a free shop: the owner's shop saw "₹0 is held"): no sentence about money, but Stop stays, in words without credits (review of #1781)
  const free = r.amountPaise === 0 || (r.amountPaise === undefined && status.holdPaise === 0);
  // "given back" is said only after a Start went through and was stopped; before any Start (not_started without a refund) nothing
  if (status.state === "not_started" && (r.state !== "refunded" || free)) return null;
  if (r.state === "refunded" && free) return null;
  const amount = r.amountText ?? r.priceText ?? formatRupeesShort(EXTRA_NUMBER_PAISE);
  if (r.state === "refunded") return <p role="status" data-part="reserve" className="m-0 text-[15px] text-muted">{t("pick.kyc.reserve.refunded", { amount })}</p>;
  return (
    <div data-part="reserve" data-state="held" data-free={free ? "" : undefined} className="flex flex-col gap-2">
      {free ? null : <p className="m-0 text-[15px] text-muted">{t("pick.kyc.reserve.held", { amount })}</p>}
      {canEdit && onCancel && status.state !== "verified" ? (
        asking ? (
          <div role="group" aria-label={t(free ? "pick.kyc.reserve.stop.free" : "pick.kyc.reserve.stop")} className="flex flex-col gap-2">
            <p className="m-0 text-[15px] text-ink">{free ? t("pick.kyc.reserve.ask.free") : t("pick.kyc.reserve.ask", { amount })}</p>
            <div className="flex flex-wrap gap-3">
              <button type="button" data-part="reserve-yes" disabled={busy} onClick={() => (setAsking(false), onCancel())} className={btnMain}>
                {t(free ? "pick.kyc.reserve.yes.free" : "pick.kyc.reserve.yes")}
              </button>
              <button type="button" disabled={busy} onClick={() => setAsking(false)} className={btnQuiet}>
                {t("pick.kyc.reserve.no")}
              </button>
            </div>
          </div>
        ) : (
          <p className="m-0">
            <button type="button" data-part="reserve-stop" disabled={busy} onClick={() => setAsking(true)} className="min-h-11 text-[15px] text-muted underline underline-offset-4">
              {t(free ? "pick.kyc.reserve.stop.free" : "pick.kyc.reserve.stop")}
            </button>
          </p>
        )
      ) : null}
    </div>
  );
}


/**
 * The live photo (selfie), VoiceLink's last step (25 Dec 2026): on a phone the front camera opens (`capture="user"`), on a computer a file is chosen; JPEG, PNG or WebP, at most 5 MB (no PDF). The shop is not held up while it is checked.
 * none / rejected: take one (rejected says why in plain words); pending: being checked; approved: done. Goes through the same upload address as the documents (`type=live_photo`), held in memory there and dropped.
 */
/**
 * A photo from a phone camera is often bigger than 5 MB: it is made smaller here before it is sent (at most 1600 pixels on the long side, JPEG), when the browser can draw it; otherwise the file goes as it is and the size
 * check below speaks. A small JPEG, PNG or WebP is sent unchanged.
 */
export async function shrinkPhoto(file: File): Promise<File> {
  if (file.size <= 2_500_000 && (LIVE_PHOTO_TYPES as readonly string[]).includes(file.type)) return file;
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return file;
  try {
    const img = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, 1600 / Math.max(img.width, img.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.width * scale);
    canvas.height = Math.round(img.height * scale);
    const g = canvas.getContext("2d");
    if (!g) return file;
    g.drawImage(img, 0, 0, canvas.width, canvas.height);
    img.close?.();
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.85));
    return blob ? new File([blob], "selfie.jpg", { type: "image/jpeg" }) : file;
  } catch {
    return file;
  }
}

export function LivePhotoStep({ t, photo, asks = 0, uploadUrl, busy, run }: { t: Say; photo: LivePhoto; asks?: number; uploadUrl: string; busy: boolean; run: FlowProps["run"] }) {
  const [file, setFile] = React.useState<File | null>(null);
  const [preparing, setPreparing] = React.useState(false);
  const [sending, setSending] = React.useState(false);
  // after a photo went through, "being checked" holds until the server says anything new: another photo state or reason, or a new ask for the photo (live_photo_needed); then the server's word is followed (review, 25 Dec 2026)
  const key = `${photo.state}:${photo.reason ?? ""}:${asks}`;
  const [sentKey, setSentKey] = React.useState<string | null>(null);
  const [seenKey, setSeenKey] = React.useState(key);
  if (seenKey !== key) {
    setSeenKey(key);
    setSentKey(null);
  }
  const picks = React.useRef(0);
  const bad = file === null ? null : file.size > LIVE_PHOTO_MAX_BYTES ? "pick.kyc.selfie.too_big" : !(LIVE_PHOTO_TYPES as readonly string[]).includes(file.type) ? "pick.kyc.selfie.type" : null;
  if (photo.state === "approved") return <p data-part="live-photo" data-state="approved" className="m-0 text-[15px] font-semibold text-ink">{t("pick.kyc.selfie.approved")}</p>;
  if (photo.state === "pending" || sentKey === key) return <p role="status" data-part="live-photo" data-state="pending" className="m-0 text-[15px] text-muted">{t("pick.kyc.selfie.pending")}</p>;
  // each choice is numbered: a big photo still being made smaller never replaces a later choice (review, 25 Dec 2026)
  const pick = (chosen: File | null | undefined) => {
    const mine = ++picks.current;
    if (!chosen) return (setFile(null), setPreparing(false));
    setPreparing(true);
    void shrinkPhoto(chosen).then((f) => {
      if (mine !== picks.current) return;
      setFile(f);
      setPreparing(false);
    });
  };
  async function send() {
    if (!file || bad) return;
    setSending(true);
    const done = await run(async () => {
      const form = new FormData();
      form.set("type", "live_photo");
      form.set("file", file);
      try {
        const res = await fetch(uploadUrl, { method: "POST", body: form, credentials: "same-origin", cache: "no-store" });
        const json = (await res.json().catch(() => null)) as KycResult | null;
        return json && typeof json === "object" && "ok" in json ? json : { ok: false, error: "down" };
      } catch {
        return { ok: false, error: "down" };
      }
    });
    setSending(false);
    // the key the answer will carry: "being checked" until it changes
    if (done) setSentKey(done.livePhoto ? `${done.livePhoto.state}:${done.livePhoto.reason ?? ""}:${asks}` : key);
  }
  const fileClass = "min-h-12 w-full rounded-lg border border-edge bg-surface px-3 py-2.5 text-base text-ink";
  return (
    <div data-part="live-photo" data-state={photo.state} className="flex flex-col gap-3 border-t border-line pt-4">
      <b className="text-base text-ink">{t("pick.kyc.selfie.t")}</b>
      {photo.state === "rejected" ? (
        <p role="alert" className="m-0 text-[15px] font-semibold text-ink">
          {t("pick.kyc.selfie.rejected")} {t(`pick.kyc.selfie.why.${photo.reason ?? "other"}`)}
        </p>
      ) : null}
      <p className="m-0 text-[15px] text-muted">{t("pick.kyc.selfie.body")}</p>
      <label htmlFor="kyc-selfie" className="text-[15px] font-semibold text-ink">
        {t("pick.kyc.selfie.file")}
      </label>
      <input id="kyc-selfie" type="file" accept="image/*" capture="user" aria-invalid={bad ? true : undefined} aria-describedby={bad ? "kyc-selfie-err" : undefined} onChange={(e) => pick(e.target.files?.[0])} className={fileClass} />
      {/* a phone that opens no camera, or a photo taken before: chosen from the gallery or the computer (no capture) */}
      <label htmlFor="kyc-selfie-file" className="text-[15px] font-semibold text-ink">
        {t("pick.kyc.selfie.choose")}
      </label>
      <input id="kyc-selfie-file" type="file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif" onChange={(e) => pick(e.target.files?.[0])} className={fileClass} />
      {preparing ? <p role="status" className="m-0 text-[15px] text-muted">{t("pick.kyc.selfie.preparing")}</p> : null}
      {bad ? <FieldError id="kyc-selfie-err" text={t(bad)} /> : null}
      <div>
        <button type="button" data-part="send-selfie" disabled={busy || sending || preparing || file === null || bad !== null} onClick={() => void send()} className={btnMain}>
          {t("pick.kyc.send")}
        </button>
      </div>
    </div>
  );
}
