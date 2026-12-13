import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { HealthStrip, Timeline, WhyNotAnswering } from "@/components/v2/app/staff/Business360";

import { pageMarker, parseCall, parseCalls, parseDiagnosis, parseProfile360, parseTimeline, sampleCallJson, sampleCallsJson, sampleDiagnosisJson, sampleProfile360Json, sampleTimelineJson } from "./biz360";
import { B360 } from "./biz360-words";
import { parseThread, parseTicket } from "./types";

const now = new Date("2026-12-13T12:00:00Z");

describe("C1's business views (docs/contracts/admin-console-business-views.md)", () => {
  it("read profile360, diagnosis, timeline, calls and one call", () => {
    expect(parseProfile360(sampleProfile360Json(now)).health.creditsLow).toBe(true);
    expect(parseDiagnosis(sampleDiagnosisJson(now)).checks.find((c) => !c.ok)?.key).toBe("credits");
    const t = parseTimeline({ ...sampleTimelineJson(now), next: { before_at: "2026-12-10T00:00:00+00:00", before_key: "invoice:S19-1" } });
    expect(t.next).toBe("before_at=2026-12-10T00%3A00%3A00%2B00%3A00&before_key=invoice%3AS19-1");
    const c = parseCalls({ ...sampleCallsJson(now), next: { before_at: "2026-12-10T00:00:00+00:00", before_id: "abc" } });
    expect(c.next).toContain("before_id=abc");
    expect(parseCall(sampleCallJson(now, "call-2"))).toMatchObject({ state: "failed", answeredAt: null, aiDisclosed: true });
  });
  it("never reads a transcript, summary or audio even when an answer carries one", () => {
    const leaky = { ...sampleCallJson(now, "call-1"), transcript: "SECRET WORDS", summary: "SECRET SUMMARY", recording_url: "https://x" };
    expect(JSON.stringify(parseCall(leaky))).not.toMatch(/SECRET|recording/);
  });
  it("a page marker from the address takes only the known names", () => {
    expect(pageMarker({ before_at: "2026-12-10T00:00:00Z", before_key: "k", evil: "x" }, "before_key")).toBe("before_at=2026-12-10T00%3A00%3A00Z&before_key=k");
    expect(pageMarker({ before_at: "2026-12-10T00:00:00Z" }, "before_id")).toBeNull();
  });
});

describe("the screens", () => {
  it("health strip, checks and timeline draw in words", () => {
    const h = renderToStaticMarkup(<HealthStrip p={parseProfile360(sampleProfile360Json(now))} />);
    expect(h).toContain("Credits low");
    expect(h).toContain("WhatsApp is connected");
    const d = renderToStaticMarkup(<WhyNotAnswering d={parseDiagnosis(sampleDiagnosisJson(now))} callHref={(id) => `/c/${id}`} />);
    expect(d).toContain("Credits are low");
    expect(d).toContain('href="/c/call-2"');
    const t = renderToStaticMarkup(<Timeline items={parseTimeline(sampleTimelineJson(now)).items} older="/older" newest={null} callsHref="/calls" />);
    expect(t).toContain("Top-up invoice");
    expect(t).toContain('href="/older"');
    expect(t).toContain('href="/calls"');
  });
});

describe("ticket deadlines and the reason for opening the business", () => {
  const base = { id: "t1", tenant_id: "e00d4db1-2c99-46a9-a273-07b9b9ff764c", status: "open", priority: "urgent", channel: "chat", waiting_minutes: 70, assignee: null, business_name: "Demo", subject: "Calls cut" };
  it("respond_in_minutes (null unless open) and reason_prefill are read", () => {
    expect(parseTicket({ ...base, respond_in_minutes: -10 }).respondInMinutes).toBe(-10);
    expect(parseTicket({ ...base, status: "waiting", respond_in_minutes: null }).respondInMinutes).toBeNull();
    expect(parseTicket(base).respondInMinutes).toBeUndefined(); // an older API: nothing drawn
    const th = parseThread({ ...base, created_at: null, last_message_at: null, messages: [], reason_prefill: { reason_code: "support_ticket", reason_text: "Ticket: Calls cut" } });
    expect(th.reasonPrefill).toEqual({ code: "support_ticket", text: "Ticket: Calls cut" });
  });
  it("says late or how long is left in words", () => {
    expect(B360.respondBy(-10)).toBe("Late by 10 min");
    expect(B360.respondBy(180)).toBe("Answer within 3 h");
  });
});
