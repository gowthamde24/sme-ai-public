import { describe, expect, it } from "vitest";

import { connectReturnOf } from "./return-path";

const T = "22222222-2222-4222-8222-222222222222";
const q = (s: string) => new URLSearchParams(s);

describe("which visits are a sign-in coming back (and so get the small standalone page, not the app)", () => {
  it("the Connectors page with a connector of ours: the connector, the word and the ticket are carried over", () => {
    const r = connectReturnOf(`/app/tenants/${T}/connectors`, q("crm=zoho_crm&result=ready&ticket=abc123DEF456"));
    expect(r?.tenantId).toBe(T);
    expect(Object.fromEntries(r?.query ?? [])).toEqual({ t: T, crm: "zoho_crm", result: "ready", ticket: "abc123DEF456" });
    expect(Object.fromEntries(connectReturnOf(`/app/tenants/${T}/connectors/`, q("crm=hubspot&result=denied"))?.query ?? [])).toEqual({ t: T, crm: "hubspot", result: "denied" });
    for (const c of ["salesforce", "pipedrive"]) expect(connectReturnOf(`/app/tenants/${T}/connectors`, q(`crm=${c}`))).not.toBeNull();
  });
  it("the Google Calendar page with its result word", () => {
    expect(Object.fromEntries(connectReturnOf(`/app/tenants/${T}/integrations/google-calendar`, q("google_calendar=connected"))?.query ?? [])).toEqual({ t: T, google_calendar: "connected" });
    expect(connectReturnOf(`/app/tenants/${T}/integrations/google-calendar`, q("google_calendar=<b>x</b>"))).toBeNull();
    expect(connectReturnOf(`/app/tenants/${T}/integrations/google-calendar`, q(""))).toBeNull();
  });
  it("an ordinary visit, another connector's word, another path, or a workspace id that is not one is NOT a return", () => {
    expect(connectReturnOf(`/app/tenants/${T}/connectors`, q(""))).toBeNull();
    expect(connectReturnOf(`/app/tenants/${T}/connectors`, q("classic=1&open=hubspot"))).toBeNull();
    expect(connectReturnOf(`/app/tenants/${T}/connectors`, q("crm=freshsales&result=ready"))).toBeNull();
    expect(connectReturnOf(`/app/tenants/${T}/lead-sources`, q("crm=zoho_crm"))).toBeNull();
    expect(connectReturnOf(`/app/tenants/${T}/connectors/extra`, q("crm=zoho_crm"))).toBeNull();
    expect(connectReturnOf("/app/tenants/not-a-uuid/connectors", q("crm=zoho_crm"))).toBeNull();
    expect(connectReturnOf("/login", q("crm=zoho_crm"))).toBeNull();
  });
  it("nothing but the known words is carried over: a made-up result, a ticket of the wrong shape, and any other parameter are dropped", () => {
    const r = connectReturnOf(`/app/tenants/${T}/connectors`, q("crm=zoho_crm&result=<script>&ticket=bad ticket!&next=//evil.example&x=1"));
    expect(Object.fromEntries(r?.query ?? [])).toEqual({ t: T, crm: "zoho_crm" });
  });
});
