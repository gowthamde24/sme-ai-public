import { dayText } from "../date-words";
import { hasBraces, mentionsMarks } from "./info-rules";

/**
 * A school's message to parents, as ONE simple thing (31 Dec 2026; planner and owner): what to tell, who gets it, when, and the message exactly as a parent reads it. This module is the pure part: the questions of each kind, the check of the answers, the wording per language
 * (C1's fixed texts, reports/school-messages-30dec.md, the way a school office writes on WhatsApp), and the schedule (the day the steps count from, the steps, "goes tomorrow at 9:00"). The server makes the campaign from the SAME functions: nothing the browser composed is trusted.
 * A child's name is never in a text (the school-message rule); the school's name is the campaign's `{{business}}`. Nothing here sends.
 */
export type MessageKind = "exam" | "event" | "holiday" | "ptm" | "info" | "fee_due";
export type Lang = "en" | "te" | "hi" | "kn";
export const MESSAGE_LANGS: readonly Lang[] = ["en", "te", "hi", "kn"];
export const INFO_MAX = 300;

/** What the person fills in. Days are YYYY-MM-DD, times HH:MM (24 hour). Only the fields of the kind are read. */
export type Fields = {
  title: string; // exam: which exam ("Term 2"); event: what ("Annual day"); holiday: the reason ("Diwali")
  first: string; // exam: first day; event/meeting: the day; holiday: first day; info: optional last day
  last: string; // exam / holiday: last day
  time: string; // event / meeting
  place: string; // event / meeting (optional)
  teacher: string; // meeting (optional)
  note: string; // exam: where the timetable is (optional); info: the text itself
  link: string; // info: one https link (optional)
  resume: string; // holiday: the day classes start again (optional: nothing is said when it is empty)
};
export const EMPTY: Fields = { title: "", first: "", last: "", time: "", place: "", teacher: "", note: "", link: "", resume: "" };

/** Which questions a kind asks (in this order); the form draws exactly these. */
export const QUESTIONS: Record<MessageKind, readonly (keyof Fields)[]> = {
  exam: ["title", "first", "last", "note"],
  event: ["title", "first", "time", "place"],
  holiday: ["title", "first", "last", "resume"],
  ptm: ["first", "time", "place", "teacher"],
  info: ["note", "link", "first"],
  fee_due: [],
};
const REQUIRED: Record<MessageKind, readonly (keyof Fields)[]> = { exam: ["title", "first", "last"], event: ["title", "first", "time"], holiday: ["title", "first"], ptm: ["first", "time"], info: ["note"], fee_due: [] };

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;
const SHORTENERS = ["bit.ly", "tinyurl.com", "goo.gl", "t.co", "is.gd", "cutt.ly", "rb.gy", "shorturl.at", "ow.ly", "buff.ly", "tiny.cc", "rebrand.ly", "lnkd.in"];
export type Problem = "required" | "day" | "resume" | "past" | "late" | "braces" | "marks" | "time" | "order" | "too_long" | "link_https" | "link_short" | "link_bad" | "link_in_text";
export type Problems = Partial<Record<keyof Fields, Problem>>;

/** A real calendar day: 2027-02-31 is not one. */
export const realDay = (d: string): boolean => DAY.test(d) && new Date(Date.UTC(Number(d.slice(0, 4)), Number(d.slice(5, 7)) - 1, Number(d.slice(8, 10)))).toISOString().slice(0, 10) === d;
const dayNum = (d: string) => Date.UTC(Number(d.slice(0, 4)), Number(d.slice(5, 7)) - 1, Number(d.slice(8, 10))) / 86_400_000;
export const addDays = (d: string, n: number): string => new Date((dayNum(d) + n) * 86_400_000).toISOString().slice(0, 10);

/** The check of the answers, field by field (one closed word each, drawn in plain language by the form).  */
export function check(kind: MessageKind, f: Fields, today?: string): Problems {
  const out: Problems = {};
  for (const k of REQUIRED[kind]) if (f[k].trim() === "") out[k] = "required";
  for (const k of ["first", "last", "resume"] as const) if (f[k] !== "" && !realDay(f[k])) out[k] = "day";
  if (kind === "holiday" && !out.resume && f.resume !== "" && !out.first && !out.last && f.resume <= (f.last || f.first)) out.resume = "resume";
  // every free field, on the server too: no marks (they have their own screen) and no {{ }} (it would be read as one of our own blanks)
  for (const k of ["title", "place", "teacher", "note"] as const) {
    if (out[k]) continue;
    if (hasBraces(f[k])) out[k] = "braces";
    else if (mentionsMarks(f[k])) out[k] = "marks";
  }
  // a day that has gone by (India today): an event or meeting that was yesterday, an exam or holiday that is over
  if (today && kind !== "fee_due") {
    const lastDay = f.last !== "" && !out.last ? f.last : f.first;
    if (f.first !== "" && !out.first && lastDay !== "" && lastDay < today) out[f.last !== "" && !out.last ? "last" : "first"] = "past";
  }
  if (f.time !== "" && !TIME.test(f.time)) out.time = "time";
  if (!out.first && !out.last && f.first !== "" && f.last !== "" && f.last < f.first) out.last = "order";
  if (kind === "info") {
    if (f.note.length > INFO_MAX) out.note = "too_long";
    else if (/https?:\/\/|www\./i.test(f.note)) out.note = "link_in_text";
    const link = f.link.trim();
    if (hasBraces(link)) out.link = "braces";
    else if (link !== "") {
      try {
        const u = new URL(link);
        if (/^http:\/\//i.test(link) || u.protocol !== "https:") out.link = "link_https";
        else if (/\s/.test(link) || u.username || u.password) out.link = "link_bad";
        else if (SHORTENERS.some((s) => u.hostname.replace(/^www\./, "") === s || u.hostname.endsWith(`.${s}`))) out.link = "link_short";
      } catch {
        out.link = /^http:\/\//i.test(link) ? "link_https" : "link_bad";
      }
    }
  }
  return out;
}

const dayWords = (lang: Lang, d: string, withYear = false) => dayText(lang, Number(d.slice(0, 4)), Number(d.slice(5, 7)), Number(d.slice(8, 10)), { month: "long", year: withYear });
/** 12-hour clock for a parent: "10 am", "10:30 am". */
export function clock12(t: string): string {
  const [h, m] = t.split(":").map(Number);
  return `${h % 12 === 0 ? 12 : h % 12}${m ? `:${String(m).padStart(2, "0")}` : ""} ${h < 12 ? "am" : "pm"}`;
}

type Ctx = { f: Fields; className: string; lang: Lang };
const cls = (c: Ctx, sep = " ") => (c.className ? `${c.className}${sep}` : "");
// "14 to 16 January" when both days are in one month (the month is said once), "30 January to 2 February" otherwise
const range = (c: Ctx) => (c.f.last && c.f.last !== c.f.first ? { from: c.f.first.slice(0, 7) === c.f.last.slice(0, 7) ? String(Number(c.f.first.slice(8, 10))) : dayWords(c.lang, c.f.first), to: dayWords(c.lang, c.f.last) } : { from: dayWords(c.lang, c.f.first), to: "" });
const resumeOn = (c: Ctx) => (c.f.resume ? dayWords(c.lang, c.f.resume) : "");
/** Hindi clock: "सुबह 10 बजे", "दोपहर 2 बजे", "शाम 5 बजे" (never "10 am बजे"). */
export function clockHi(t: string): string {
  const [h, m] = t.split(":").map(Number);
  const part = h < 12 ? "सुबह" : h < 16 ? "दोपहर" : h < 20 ? "शाम" : "रात";
  return `${part} ${h % 12 === 0 ? 12 : h % 12}${m ? `:${String(m).padStart(2, "0")}` : ""} बजे`;
}

type Make = (c: Ctx) => string;
const SCHOOL = "{{business}}";
const WORDS: Record<Exclude<MessageKind, "info" | "fee_due">, Record<Lang, Make>> = {
  exam: {
    en: (c) => `Hello, ${cls(c, ": ")}${c.f.title} exams start on ${dayWords("en", c.f.first)}. ${c.f.note ? `The timetable: ${c.f.note}.` : `The last exam is on ${dayWords("en", c.f.last)}.`} All the best! – ${SCHOOL}`,
    te: (c) => `నమస్తే, ${cls(c, ": ")}${c.f.title} exams ${dayWords("te", c.f.first)} నుంచి start అవుతాయి. ${c.f.note ? `Timetable: ${c.f.note}.` : `చివరి exam ${dayWords("te", c.f.last)} న.`} All the best! – ${SCHOOL}`,
    hi: (c) => `नमस्ते, ${cls(c, ": ")}${c.f.title} परीक्षा ${dayWords("hi", c.f.first)} से शुरू होगी। ${c.f.note ? `टाइमटेबल: ${c.f.note}.` : `आख़िरी परीक्षा ${dayWords("hi", c.f.last)} को है।`} ऑल द बेस्ट! – ${SCHOOL}`,
    kn: (c) => `ನಮಸ್ಕಾರ, ${cls(c, ": ")}${c.f.title} ಪರೀಕ್ಷೆ ${dayWords("kn", c.f.first)} ರಿಂದ ಶುರು ಆಗುತ್ತೆ. ${c.f.note ? `ಟೈಮ್‌ಟೇಬಲ್: ${c.f.note}.` : `ಕೊನೆಯ ಪರೀಕ್ಷೆ ${dayWords("kn", c.f.last)} ರಂದು.`} ಆಲ್ ದಿ ಬೆಸ್ಟ್! – ${SCHOOL}`,
  },
  event: {
    en: (c) => `Hello, ${c.f.title} is on ${dayWords("en", c.f.first)} at ${clock12(c.f.time)} ${c.f.place ? `at ${c.f.place}` : "in the school"}. Parents are welcome. – ${SCHOOL}`,
    te: (c) => `నమస్తే, ${c.f.title} ${dayWords("te", c.f.first)} ${clock12(c.f.time)} కి ${c.f.place ? c.f.place : "school"} లో ఉంది. Parents అందరూ రండి. – ${SCHOOL}`,
    hi: (c) => `नमस्ते, ${c.f.title} ${dayWords("hi", c.f.first)} को ${clockHi(c.f.time)} ${c.f.place ? c.f.place : "स्कूल"} में है। सभी पेरेंट्स आइए। – ${SCHOOL}`,
    kn: (c) => `ನಮಸ್ಕಾರ, ${c.f.title} ${dayWords("kn", c.f.first)} ${clock12(c.f.time)} ಕ್ಕೆ ${c.f.place ? c.f.place : "ಸ್ಕೂಲ್"}ನಲ್ಲಿ ಇದೆ. ಪೇರೆಂಟ್ಸ್ ಎಲ್ಲರೂ ಬನ್ನಿ. – ${SCHOOL}`,
  },
  holiday: {
    en: (c) => { const r = range(c); return `Hello, the school is closed ${r.to ? `from ${r.from} to ${r.to}` : `on ${r.from}`} for ${c.f.title}.${c.f.resume ? ` Classes start again on ${resumeOn(c)}.` : ""} – ${SCHOOL}`; },
    te: (c) => { const r = range(c); return `నమస్తే, ${c.f.title} వల్ల ${r.to ? `${r.from} నుంచి ${r.to} వరకు` : r.from} school కి holiday.${c.f.resume ? ` మళ్ళీ ${resumeOn(c)} నుంచి classes ఉంటాయి.` : ""} – ${SCHOOL}`; },
    hi: (c) => { const r = range(c); return `नमस्ते, ${c.f.title} की वजह से ${r.to ? `${r.from} से ${r.to} तक` : `${r.from} को`} स्कूल बंद रहेगा।${c.f.resume ? ` ${resumeOn(c)} से क्लास फिर शुरू होंगी।` : ""} – ${SCHOOL}`; },
    kn: (c) => { const r = range(c); return `ನಮಸ್ಕಾರ, ${c.f.title} ಕಾರಣ ${r.to ? `${r.from} ರಿಂದ ${r.to} ವರೆಗೆ` : r.from} ಸ್ಕೂಲ್‌ಗೆ ರಜೆ.${c.f.resume ? ` ${resumeOn(c)} ರಿಂದ ಮತ್ತೆ ಕ್ಲಾಸ್ ಇರುತ್ತೆ.` : ""} – ${SCHOOL}`; },
  },
  ptm: {
    en: (c) => `Hello, the parent-teacher meeting for ${c.className || "your child's class"} is on ${dayWords("en", c.f.first)} at ${clock12(c.f.time)}${c.f.place ? ` at ${c.f.place}` : ""}${c.f.teacher ? `, with ${c.f.teacher}` : ""}. Please come. – ${SCHOOL}`,
    te: (c) => `నమస్తే, ${cls(c)}parent-teacher meeting ${dayWords("te", c.f.first)} ${clock12(c.f.time)} కి ఉంది${c.f.place ? `, ${c.f.place} లో` : ""}${c.f.teacher ? `, ${c.f.teacher} గారితో` : ""}. తప్పకుండా రండి. – ${SCHOOL}`,
    hi: (c) => `नमस्ते, ${c.className ? `${c.className} की ` : ""}पेरेंट-टीचर मीटिंग ${dayWords("hi", c.f.first)} को ${clockHi(c.f.time)} है${c.f.place ? `, ${c.f.place} में` : ""}${c.f.teacher ? `, ${c.f.teacher} के साथ` : ""}। ज़रूर आइए। – ${SCHOOL}`,
    kn: (c) => `ನಮಸ್ಕಾರ, ${cls(c)}ಪೇರೆಂಟ್-ಟೀಚರ್ ಮೀಟಿಂಗ್ ${dayWords("kn", c.f.first)} ${clock12(c.f.time)} ಕ್ಕೆ ಇದೆ${c.f.place ? `, ${c.f.place} ನಲ್ಲಿ` : ""}${c.f.teacher ? `, ${c.f.teacher} ಅವರೊಂದಿಗೆ` : ""}. ತಪ್ಪದೆ ಬನ್ನಿ. – ${SCHOOL}`,
  },
};
const HELLO: Record<Lang, string> = { en: "Hello", te: "నమస్తే", hi: "नमस्ते", kn: "ನಮಸ್ಕಾರ" };
const LAST_DAY: Record<Lang, string> = { en: "Last day", te: "చివరి రోజు", hi: "आख़िरी दिन", kn: "ಕೊನೆಯ ದಿನ" };
const FEE: Record<Lang, string> = {
  en: `Hello, the fee of {{amount}} is due on {{due_date}}. Please pay at the school office or by UPI. Thank you. – ${SCHOOL}`,
  te: `నమస్తే, {{amount}} fee {{due_date}} లోపు కట్టాలి. School office లో లేదా UPI తో కట్టండి. Thank you. – ${SCHOOL}`,
  hi: `नमस्ते, {{amount}} की फीस {{due_date}} तक जमा करनी है। स्कूल ऑफिस में या UPI से दे दीजिए। धन्यवाद। – ${SCHOOL}`,
  kn: `ನಮಸ್ಕಾರ, {{amount}} ಫೀಸ್ {{due_date}} ಒಳಗೆ ಕಟ್ಟಬೇಕು. ಸ್ಕೂಲ್ ಆಫೀಸ್‌ನಲ್ಲಿ ಅಥವಾ UPI ಮೂಲಕ ಕಟ್ಟಿ. ಧನ್ಯವಾದಗಳು. – ${SCHOOL}`,
};

/** The message exactly as a parent reads it in this language (the school's name stays `{{business}}` until it is sent; `bubble` fills it). `className` is "" for the whole school. */
export function compose(kind: MessageKind, f: Fields, lang: Lang, className = ""): string {
  const c: Ctx = { f: { ...f, title: f.title.trim(), note: f.note.trim(), place: f.place.trim(), teacher: f.teacher.trim() }, className, lang };
  if (kind === "fee_due") return FEE[lang];
  if (kind === "info") {
    const link = f.link.trim();
    return `${HELLO[lang]}, ${className ? `${className}: ` : ""}${c.f.note}${f.first ? ` ${LAST_DAY[lang]}: ${dayWords(lang, f.first)}.` : ""}${link ? ` ${link}` : ""} – ${SCHOOL}`;
  }
  return WORDS[kind][lang](c);
}
/** For the bubble and the confirm page: the school's name and, for a fee reminder, example values. */
export const bubble = (text: string, school: string, example?: { amount: string; due: string }): string => text.replaceAll("{{business}}", school).replaceAll("{{amount}}", example?.amount ?? "{amount}").replaceAll("{{due_date}}", example?.due ?? "{date}");

/** The internal name of the campaign, made here ("Exam, Term 2, Class 5"): the person never types one. At most 100 characters. */
export function nameOf(kind: MessageKind, f: Fields, className: string, kindWord: string): string {
  const what = kind === "exam" || kind === "event" || kind === "holiday" ? f.title.trim() : kind === "info" ? f.note.trim().slice(0, 30) : "";
  return [kindWord, what, className].filter(Boolean).join(", ").slice(0, 100);
}

// ---- when: the schedule ---------------------------------------------------------------------------------------------------------------------------------------
/** Calling and message hours in India: a message waits for 09:00 (nothing goes from 21:00 to 09:00). */
export const QUIET_FROM = 21 * 60;
export const QUIET_TO = 9 * 60;
export type When = { mode: "now" | "day"; day: string; time: string; remind: boolean };
export type Plan = { anchor: string; steps: { offset_days: number; time: string }[]; firstDay: string; firstTime: string; tomorrow: boolean; reminderDay: string | null };

const pad = (n: number) => String(n).padStart(2, "0");
/** The anchor day the steps count from, per kind: the exam's first day, the event day, the meeting day, the holiday's first day, the info's own day (or the day it goes). */
export function anchorOf(kind: MessageKind, f: Fields, sendDay: string): string {
  return f.first || sendDay;
}
/**
 * The steps of a message: the first goes at once ("now": in a quarter of an hour, or at 09:00 if that is in the quiet hours) or on the chosen day and time (never inside the quiet hours: a time before 09:00 or from 21:00 moves to 09:00), and, when
 * ticked, ONE reminder at 09:00 the day before the anchor day (exam, event, meeting and fee only; never before the first step). Steps count in days from the anchor day, as the campaign engine wants (-60 to 180).
 */
export function plan(kind: MessageKind, f: Fields, when: When, nowIst: { day: string; minutes: number }): Plan | null {
  if (kind === "fee_due") {
    // a fee reminder counts from each parent's OWN due day (the ledger knows it): on that day at the chosen time (10:00 when none), and, when ticked, once more at 9:00 the day before
    const t = TIME.test(when.time) ? when.time : "10:00";
    const [h, m] = t.split(":").map(Number);
    const at = h * 60 + m >= QUIET_FROM || h * 60 + m < QUIET_TO ? "10:00" : t;
    return { anchor: "", steps: [...(when.remind ? [{ offset_days: -1, time: "09:00" }] : []), { offset_days: 0, time: at }], firstDay: "", firstTime: at, tomorrow: false, reminderDay: null };
  }
  let sendDay = nowIst.day;
  let sendMin: number;
  let tomorrow = false;
  if (when.mode === "now") {
    sendMin = nowIst.minutes + 15;
    if (sendMin >= QUIET_FROM || sendMin < QUIET_TO) {
      if (sendMin >= QUIET_FROM) sendDay = addDays(sendDay, 1);
      sendMin = QUIET_TO;
      tomorrow = sendDay !== nowIst.day;
    }
  } else {
    if (!DAY.test(when.day) || !TIME.test(when.time)) return null;
    sendDay = when.day;
    const [h, m] = when.time.split(":").map(Number);
    sendMin = h * 60 + m;
    if (sendMin >= QUIET_FROM) {
      sendDay = addDays(sendDay, 1);
      sendMin = QUIET_TO;
    } else if (sendMin < QUIET_TO) sendMin = QUIET_TO;
  }
  const anchor = anchorOf(kind, f, sendDay);
  const rel = (d: string) => dayNum(d) - dayNum(anchor);
  const time = `${pad(Math.floor(sendMin / 60))}:${pad(sendMin % 60)}`;
  const steps = [{ offset_days: rel(sendDay), time }];
  let reminderDay: string | null = null;
  const canRemind = kind === "exam" || kind === "event" || kind === "ptm";
  if (when.remind && canRemind) {
    reminderDay = addDays(anchor, -1);
    if (reminderDay > sendDay) steps.push({ offset_days: -1, time: "09:00" });
    else reminderDay = null;
  }
  if (steps.some((s) => s.offset_days < -60 || s.offset_days > 180)) return null;
  return { anchor, steps, firstDay: sendDay, firstTime: time, tomorrow, reminderDay };
}

/**
 * What is wrong with WHEN, in words the person can fix: "past" (the chosen day and time have gone by), "after" (it would go after the day it is about: an event on the 10th cannot be told on the 11th). Null = fine. A fee reminder counts from each parent's own due day: nothing to check.
 */
export function whenProblem(kind: MessageKind, f: Fields, when: When, nowIst: { day: string; minutes: number }): "past" | "after" | "late" | "started" | "afterstart" | null {
  if (kind === "fee_due") return null;
  const p = plan(kind, f, when, nowIst);
  if (!p) return null;
  const [h, m] = p.firstTime.split(":").map(Number);
  if (when.mode === "day" && (p.firstDay < nowIst.day || (p.firstDay === nowIst.day && h * 60 + m <= nowIst.minutes))) return "past";
  // the day it is about: an exam or holiday runs to its LAST day (one that has started is still fine while its last day is ahead); the others are about their one day
  const lastDay = kind === "exam" || kind === "holiday" ? f.last || f.first : f.first;
  if (lastDay !== "" && p.firstDay > lastDay) return "after";
  // an event or meeting on the first day itself: the message must go BEFORE it starts (messages wait for 9 am: 'now' at 21:00 for 08:00 tomorrow would go at 9 am, after the start)
  if ((kind === "event" || kind === "ptm") && f.first !== "" && TIME.test(f.time)) {
    // the moment asked for (before the quiet hours move it): on the event day at or after its start = it has simply started; only the wait for 9 am pushing it past the start = 'late'
    const rawDay = when.mode === "now" ? nowIst.day : when.day;
    const rawMin = when.mode === "now" ? nowIst.minutes + 15 : Number(when.time.slice(0, 2)) * 60 + Number(when.time.slice(3, 5));
    const startMin = Number(f.time.slice(0, 2)) * 60 + Number(f.time.slice(3, 5));
    // it has REALLY started (now is past its start) = "started"; the chosen time is only later than its start (it has not begun yet) = "afterstart"
    if (rawDay === f.first && rawMin >= startMin) return nowIst.day === f.first && nowIst.minutes >= startMin ? "started" : "afterstart";
    if (p.firstDay === f.first && p.firstTime >= f.time) return "late";
  }
  return null;
}

/** The India clock now: today's day (YYYY-MM-DD) and the minutes since midnight (the same on the server and in the browser). */
export function indiaClock(now: Date = new Date()): { day: string; minutes: number } {
  const p = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(now);
  const g = (t: string) => p.find((x) => x.type === t)?.value ?? "0";
  return { day: `${g("year")}-${g("month")}-${g("day")}`, minutes: Number(g("hour")) * 60 + Number(g("minute")) };
}
