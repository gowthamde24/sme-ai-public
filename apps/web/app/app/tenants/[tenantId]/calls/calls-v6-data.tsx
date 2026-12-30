import { redirect } from "next/navigation";

import { ownCallHours } from "@/lib/limits/night";
import { readLimitsRaw } from "@/lib/limits/source";
import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { CallsV6 } from "@/components/v2/app/calls/v6/CallsV6";
import { Repoll } from "@/components/v2/app/calls/v6/Lazy";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { TALK_WORDS } from "@/lib/browser-voice/talk-words";
import { getCall, getCallCounts, listCalls, type CallCounts, type CallDetail, type CallsPage } from "@/lib/api/calls";
import { ApiAuthError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { fetchTimeline, type TimelineItem } from "@/lib/api/customer-timeline";
import { callsHref, parseCallsQuery, shortWhen } from "@/lib/calls/filter";
import { CallingRules } from "@/components/v2/app/calls/panel/CallingRules";
import { practiceEmployees } from "@/lib/employees/practice";
import { HearItYourself } from "@/components/v2/app/calls/panel/Lazy";
import { EditName } from "@/components/v2/app/name/EditName";
import { nameToEdit } from "@/lib/names/edit-name";
import { mayEditName } from "@/lib/names/may-edit";
import { browserVoice, callSearchScreens, callsPanel, jobsScreens, teachScreens, testCallButtons } from "@/lib/screens/flag";

import { hangUpCallAction } from "./actions";
import { approveCallQuoteAction, reportComplaintAction, whisperCallAction } from "./v6-actions";
import { editCallerNameAction } from "../edit-name-actions";
import { teachAction, undoTeachAction } from "../teach-actions";
import { confirmationAction, slotsAction } from "../visits/visits-actions";
import { bookVisitFromCallAction } from "./book-visit-actions";
import { mayBookFromCall } from "@/lib/calls/visit-asked";
import { answerRefusalAction } from "./actions";

/** The moment the page is drawn (ms), read once, so every "today" on it agrees. */
const clock = (): number => Date.now();

/** The next page of calls follows the API's cursor (`?cursor=`, a time the API gave); kept as the existing page does. */
const cursorOf = (raw: string | string[] | undefined): string | null => {
  const v = Array.isArray(raw) ? raw[0] : raw;
  return v && v.length <= 40 && !Number.isNaN(Date.parse(v)) ? v : null;
};

/**
 * The Calls page of design system v6 (DESIGN_V6), for /calls and /calls/[callId] alike: the list the API sent, the filters from the address, and the open call (its detail, and its customer's timeline for the outcome card). The role is the one the page already read. Owner and Admin
 * get Teach this (when TEACH_SCREENS is on), Approve, Whisper, Take over and End; Sales reads the list and the summary (the API gives Sales no transcript); a Viewer never gets here. A part that cannot be read says so in its place and the rest still draws.
 */
/**
 * The reads of the Calls page that need nothing of the person's role: started by the page AT ONCE, beside its read of the workspace (job fast-taps, 30 Dec 2026: the list, the counts and the rules' hours were asked only after the workspace had answered, and the opened
 * call after those). The opened call is asked beside the list, not after it; its customer's timeline needs the call's own answer and stays after it.
 */
export function startCallsV6Reads(o: { token: string; tenantId: string; callId: string | null; searchParams: Record<string, string | string[] | undefined> }) {
  const { token, tenantId } = o;
  const query = parseCallsQuery(o.searchParams);
  const cursor = cursorOf(o.searchParams.cursor);
  const callId = o.callId && isCanonicalUuid(o.callId) ? o.callId : null;
  const settled = Promise.allSettled([listCalls(token, tenantId, cursor, query.bucket), getCallCounts(token, tenantId), callsPanel() ? readLimitsRaw({ token, tenantId }) : Promise.resolve(null)]);
  const call = callId ? getCall(token, tenantId, callId).then((c) => ({ ok: true as const, c }), (error: unknown) => ({ ok: false as const, error })) : null;
  return { settled, call };
}
export type CallsEarly = ReturnType<typeof startCallsV6Reads>;

export async function CallsV6Page(o: { token: string; tenantId: string; role: string; callId: string | null; searchParams: Record<string, string | string[] | undefined>; /** The reads the page already started (startCallsV6Reads), so they run beside its read of the workspace. */ early?: CallsEarly }) {
  const { token, tenantId, role } = o;
  const lang = await getLang();
  const base = `/app/tenants/${tenantId}`;
  const query = parseCallsQuery(o.searchParams);
  const cursor = cursorOf(o.searchParams.cursor);
  const callId = o.callId && isCanonicalUuid(o.callId) ? o.callId : null;
  const owner = role === "owner";
  const writer = owner || role === "admin";

  let page: CallsPage | null = null;
  let call: CallDetail | null = null;
  let timeline: TimelineItem[] | null = null;
  const simple = jobsScreens() !== "off";
  // CALLS_PANEL: the rules, and (for the Owner and Admin, where BROWSER_VOICE is on) the browser test call with the words of the talk body it draws
  const panel = callsPanel();
  const hear = panel && writer && browserVoice();
  // the lines of the browser test call are asked beside the list, not before it
  const practisingAsked = hear ? practiceEmployees(token, tenantId) : Promise.resolve([] as Awaited<ReturnType<typeof practiceEmployees>>);
  practisingAsked.catch(() => undefined); // (a rejection that lands while the page waits is not lost: it raises where the page awaits it)
  const started = o.early ?? startCallsV6Reads({ token, tenantId, callId: o.callId, searchParams: o.searchParams });
  const words = wordsFor(lang, ["calls6.", "cpl.", "cb.", "calling.rules.", "ph.", "oc.", "outcome.cat.", "outcome.result.", "dst.teach", "today.err.", ...(mayBookFromCall(role) ? ["visits.slot.", "visits.closed.", "visits.wa."] : []), ...(simple ? ["jobs.pg.calls."] : []), ...(panel ? ["cpn.hear."] : []), ...(hear ? ["pr.", ...TALK_WORDS, "tt.practice."] : [])], ["cs.open", "li.reload", "dta.btn.working", "lsrc.copy", "lsrc.copied", ...(simple ? ["jobs.pg.more"] : [])]);
  const now = clock();
  // the tabs' counts come with the list; an API without the counts route (404) or one that cannot be read leaves the tabs out and the plain list stays
  const [listed, counted, limitsRead] = await started.settled;
  const practising = await practisingAsked;
  // the business's own calling hours under the rules' "10:00 to 21:00" (app audit 22 Dec, item 22)
  const ownHours = ownCallHours(limitsRead.status === "fulfilled" ? limitsRead.value : null, (k, v) => (words[k] ?? k).replace(/\{(\w+)\}/g, (_m, n: string) => v?.[n] ?? ""));
  let counts: CallCounts | null = null;
  if (listed.status === "fulfilled") page = listed.value;
  else if (listed.reason instanceof ApiAuthError) redirect("/login");
  if (counted.status === "fulfilled") counts = counted.value;
  else if (counted.reason instanceof ApiAuthError) redirect("/login");
  // the opened call is the one in the address and no other: the plain page opens nothing (owner, 27 Dec 2026)
  if (callId && started.call) {
    const got = await started.call;
    if (got.ok) call = got.c;
    else if (got.error instanceof ApiAuthError) redirect("/login");
  }
  if (call?.leadId && !call.live) {
    timeline = await fetchTimeline(token, tenantId, call.leadId, null, 30).then((p) => p.items).catch((e) => (e instanceof ApiAuthError ? redirect("/login") : null));
  }

  const when = (iso: string) => new Intl.DateTimeFormat(`${lang}-IN`, { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }).format(new Date(iso));
  let language: string | null = null;
  try {
    language = call?.language ? (new Intl.DisplayNames([lang], { type: "language" }).of(call.language) ?? null) : null;
  } catch {
    language = null;
  }
  const top = panel ? (
    <div className="flex min-w-0 flex-col gap-4">
      {hear ? <HearItYourself employees={practising} words={words} language={new Intl.DisplayNames([lang], { type: "language" }).of(lang) ?? lang} base={base} /> : null}
      <CallingRules words={words} open={false} own={ownHours} />
    </div>
  ) : null;
  const takeOverUrl: string | null = null; // listening in and taking over is not offered at launch (owner, 18 Nov): the API answers 409 takeover_unavailable
  const liveControls = call && call.live
    ? {
        whisper: writer && call.state === "in_progress" ? whisperCallAction.bind(null, tenantId, call.id) : null,
        end: writer ? hangUpCallAction.bind(null, tenantId, call.id) : null,
        takeOver: takeOverUrl ? { url: takeOverUrl, tokenUrl: `${base}/calls/${call.id}/take-over-token` } : null,
        ringing: call.state !== "in_progress",
      }
    : null;
  const olderHref = page?.nextCursor ? `${callsHref(base, query)}${callsHref(base, query).includes("?") ? "&" : "?"}cursor=${encodeURIComponent(page.nextCursor)}` : null;
  const anyLive = (page?.items.some((c) => c.live) ?? false) || call?.live === true;
  return (
    <CallsV6
      words={words}
      lang={lang}
      base={base}
      query={query}
      calls={page?.items ?? null}
      now={now}
      olderHref={olderHref}
      partial={olderHref !== null || cursor !== null}
      selectedId={callId}
      selected={callId ? { call, timeline } : null}
      shortWhen={(iso) => shortWhen(iso, now, lang)}
      when={when}
      language={language}
      canRead={writer}
      teach={writer && teachScreens() !== "off" ? { save: teachAction.bind(null, tenantId), undo: undoTeachAction.bind(null, tenantId) } : null}
      approve={writer ? approveCallQuoteAction.bind(null, tenantId) : null}
      bookVisit={mayBookFromCall(role) && call?.visitAsked?.bookable ? { book: bookVisitFromCallAction.bind(null, tenantId), slots: slotsAction.bind(null, tenantId), confirmation: confirmationAction.bind(null, tenantId, "callId") } : null}
      complaint={writer && call ? reportComplaintAction.bind(null, tenantId, call.id) : null}
      refusal={(role === "owner" || role === "admin") && call ? answerRefusalAction.bind(null, tenantId, call.id) : null}
      liveControls={liveControls}
      editName={call && !call.live && !call.testCall && !call.sandbox && !call.simulated && mayEditName(role) ? <EditName key={call.id} words={wordsFor(lang, ["ename."])} name={nameToEdit(call.who)} save={editCallerNameAction.bind(null, tenantId, call.id)} /> : null}
      help={helpTipFor(lang, base, "calls", true)}
      testHref={owner && testCallButtons() ? `${base}/calls?test=1` : null}
      top={top}
      repoll={anyLive && !cursor ? <Repoll seconds={page?.pollAfterS ?? 5} /> : null}
      simple={simple}
      counts={counts}
      searchInside={writer && callSearchScreens() ? `${base}/calls/search` : null}
    />
  );
}
