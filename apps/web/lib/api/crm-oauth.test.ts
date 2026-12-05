import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: (...a: unknown[]) => request(...a) }));

import { ApiContractError } from "./client";
import { crmAuthorizeUrl, crmOf, isTicket, OAUTH_VARIANTS, startCrmConnect } from "./crm-oauth";

const T = "11111111-1111-4111-8111-111111111111";
const zoho = "https://accounts.zoho.com/oauth/v2/auth?scope=ZohoCRM.modules.leads.READ,ZohoCRM.modules.leads.CREATE&client_id=x&response_type=code&access_type=offline&prompt=consent&redirect_uri=https%3A%2F%2Fapi.example%2Fcb&state=abc.def";
const sf = "https://login.salesforce.com/services/oauth2/authorize?response_type=code&client_id=x&scope=api%20refresh_token&prompt=login%20consent&code_challenge=AbC-_1&state=s";
beforeEach(() => request.mockReset());

describe("Connect with Zoho / Salesforce: only the provider's own sign-in address is ever followed", () => {
  it("accepts the provider's own sign-in page whatever is in the query, and nothing else", () => {
    expect(crmAuthorizeUrl("zoho_crm", zoho)).toBe(zoho);
    for (const dc of ["in", "eu", "com.au", "jp", "ca", "sa", "uk", "cn", "com.cn"]) expect(crmAuthorizeUrl("zoho_crm", zoho.replace("accounts.zoho.com", `accounts.zoho.${dc}`)), dc).not.toBeNull();
    expect(crmAuthorizeUrl("salesforce", sf)).toBe(sf);
    expect(crmAuthorizeUrl("salesforce", sf.replace("login.", "test."))).not.toBeNull();
    // a query with any characters a provider or our own signature may use (5 Dec 2026: a strict list of letters turned a good answer away)
    for (const q of ["a=b*c!d", "state=ab(cd)ef", "x=1;y=2", "e=a@b.c", "s=%E0%A4%85&t=a+b&u=a~b", "state=eyJ0IjoiNjNlOWNl.dGhpcy1pcw==", "n=O'Brien", "z=$1"]) expect(crmAuthorizeUrl("zoho_crm", `https://accounts.zoho.com/oauth/v2/auth?${q}`), q).not.toBeNull();
    for (const evil of [
      "http://accounts.zoho.com/oauth/v2/auth?x=1",
      "https://accounts.zoho.com.evil.example/oauth/v2/auth?x=1",
      "https://evil.example/?https://accounts.zoho.com/oauth/v2/auth?x=1",
      "https://accounts.zoho.com/oauth/v2/auth?x=1 y",
      "https://accounts.zoho.com@evil.example/oauth/v2/auth?x=1",
      "https://user:pw@accounts.zoho.com/oauth/v2/auth?x=1",
      "https://accounts.zoho.com:8443/oauth/v2/auth?x=1",
      "https://accounts.zoho.com/other/path?x=1",
      "https://eviLaccounts.zoho.com/oauth/v2/auth?x=1",
      "https://accounts.zoho.evil/oauth/v2/auth?x=1",
      "javascript:alert(1)",
      "//accounts.zoho.com/oauth/v2/auth?x=1",
      "",
      7,
      null,
    ])
      expect(crmAuthorizeUrl("zoho_crm", evil), String(evil)).toBeNull();
    for (const evil of ["https://login.salesforce.com.evil.example/services/oauth2/authorize?x=1", "https://login.salesforce.com/other?x=1", "https://evil.salesforce.com/services/oauth2/authorize?x=1", "http://login.salesforce.com/services/oauth2/authorize?x=1"]) expect(crmAuthorizeUrl("salesforce", evil), evil).toBeNull();
    expect(crmAuthorizeUrl("salesforce", zoho)).toBeNull();
    expect(crmAuthorizeUrl("zoho_crm", sf)).toBeNull();
  });
  it("the answer the API gave on staging for Zoho (5 Dec 2026, 200): the address is followed, whatever the shape of expires_at", async () => {
    const real = "https://accounts.zoho.com/oauth/v2/auth?scope=ZohoCRM.modules.leads.READ,ZohoCRM.modules.leads.CREATE,ZohoCRM.modules.leads.UPDATE,ZohoCRM.modules.notes.CREATE&client_id=1000.ABCDEF1234567890ABCDEF&response_type=code&access_type=offline&prompt=consent&redirect_uri=https%3A%2F%2Fsme-api-620338396268.asia-south1.run.app%2Fv1%2Fintegrations%2Fcrm%2Fzoho_crm%2Fcallback&state=eyJ0IjoiNjNlOWNlN2YtMDAwMC00MDAwLTgwMDAtMDAwMDAwMDAwMDAxIiwicCI6IjEyMyIsImMiOiJ6b2hvX2NybSIsImUiOjE3OTY0ODIxMjh9.c2lnbmF0dXJlLWJhc2U2NHVybC1fLQ";
    for (const expires of ["2026-12-05T15:12:28Z", "2026-12-05T15:12:28.123456+00:00", "2026-12-05 15:12:28+00:00", "soon", null, 1796482128]) {
      request.mockResolvedValueOnce({ authorize_url: real, expires_at: expires });
      const out = await startCrmConnect("tok", T, "zoho_crm");
      expect(out.url, String(expires)).toBe(real);
    }
  });
  it("an answer with no address, or with one that is not Zoho's, names the step in the error (for the small print)", async () => {
    request.mockResolvedValueOnce({ expires_at: "2026-12-05T15:12:28Z" });
    await expect(startCrmConnect("tok", T, "zoho_crm")).rejects.toThrow("authorize_url_missing");
    request.mockResolvedValueOnce({ authorize_url: "https://evil.example/oauth/v2/auth?x=1" });
    await expect(startCrmConnect("tok", T, "zoho_crm")).rejects.toThrow("authorize_url_not_the_providers");
  });
  it("starts the flow: no body for Zoho or the real Salesforce; the test-account choice for Salesforce only", async () => {
    request.mockResolvedValue({ authorize_url: sf, expires_at: "2026-12-05T10:00:00Z" });
    expect(await startCrmConnect("tok", T, "salesforce", "sandbox")).toEqual({ url: sf, expiresAt: "2026-12-05T10:00:00Z" });
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/salesforce/connect/start`, "tok", { method: "POST", body: JSON.stringify({ variant: "sandbox" }) });
    await startCrmConnect("tok", T, "salesforce");
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/salesforce/connect/start`, "tok", { method: "POST" });
    request.mockResolvedValue({ authorize_url: zoho, expires_at: "2026-12-05T10:00:00Z" });
    await startCrmConnect("tok", T, "zoho_crm", "sandbox"); // a test-account word means nothing for Zoho: not sent
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/zoho_crm/connect/start`, "tok", { method: "POST" });
  });
  it("an answer with an address that is not the provider's, or a workspace id that is not one, is a contract error", async () => {
    request.mockResolvedValue({ authorize_url: "https://evil.example/", expires_at: "2026-12-05T10:00:00Z" });
    await expect(startCrmConnect("tok", T, "zoho_crm")).rejects.toThrow(ApiContractError);
    await expect(startCrmConnect("tok", "not-a-uuid", "zoho_crm")).rejects.toThrow(ApiContractError);
    expect(request).toHaveBeenCalledTimes(1);
  });
  it("knows its four connectors, the one choice each may carry, and the shape of a ticket", () => {
    for (const c of ["zoho_crm", "salesforce", "hubspot", "pipedrive"]) expect(crmOf(c)).toBe(c);
    expect(crmOf("freshsales")).toBeNull();
    expect(OAUTH_VARIANTS).toEqual({ zoho_crm: [], salesforce: ["sandbox", "my_domain"], hubspot: ["eu"], pipedrive: [] });
    expect(isTicket("abc123DEF456")).toBe(true);
    for (const bad of ["abc", "bad ticket!", "x".repeat(200), 7, null]) expect(isTicket(bad)).toBe(false);
  });
  it("HubSpot signs in on app.hubspot.com or its regional host (Europe), Pipedrive on oauth.pipedrive.com: the host and the path exactly", () => {
    const hs = "https://app.hubspot.com/oauth/authorize?client_id=x&redirect_uri=https%3A%2F%2Fapi.example%2Fcb&scope=crm.objects.contacts.read%20crm.objects.contacts.write&state=s";
    expect(crmAuthorizeUrl("hubspot", hs)).toBe(hs);
    expect(crmAuthorizeUrl("hubspot", hs.replace("app.hubspot.com", "app-eu1.hubspot.com"))).not.toBeNull();
    const pd = "https://oauth.pipedrive.com/oauth/authorize?client_id=x&redirect_uri=https%3A%2F%2Fapi.example%2Fcb&state=s";
    expect(crmAuthorizeUrl("pipedrive", pd)).toBe(pd);
    for (const evil of ["https://app.hubspot.com.evil.example/oauth/authorize?x=1", "https://evil.hubspot.com/oauth/authorize?x=1", "https://app.hubspot.com/other?x=1", "http://app.hubspot.com/oauth/authorize?x=1", "https://app.hubspot.com@evil.example/oauth/authorize?x=1"]) expect(crmAuthorizeUrl("hubspot", evil), evil).toBeNull();
    for (const evil of ["https://oauth.pipedrive.com.evil.example/oauth/authorize?x=1", "https://api.pipedrive.com/oauth/authorize?x=1", "https://oauth.pipedrive.com/other?x=1"]) expect(crmAuthorizeUrl("pipedrive", evil), evil).toBeNull();
    expect(crmAuthorizeUrl("pipedrive", hs)).toBeNull();
    expect(crmAuthorizeUrl("hubspot", pd)).toBeNull();
  });
  it("sends the one choice a tool may carry and nothing else: HubSpot eu, Salesforce sandbox; Pipedrive and Zoho never a body", async () => {
    request.mockResolvedValue({ authorize_url: "https://app-eu1.hubspot.com/oauth/authorize?x=1", expires_at: "2026-12-05T10:00:00Z" });
    await startCrmConnect("tok", T, "hubspot", "eu");
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/hubspot/connect/start`, "tok", { method: "POST", body: JSON.stringify({ variant: "eu" }) });
    await startCrmConnect("tok", T, "hubspot");
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/hubspot/connect/start`, "tok", { method: "POST" });
    await startCrmConnect("tok", T, "hubspot", "sandbox"); // not HubSpot's choice: not sent
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/hubspot/connect/start`, "tok", { method: "POST" });
    request.mockResolvedValue({ authorize_url: "https://oauth.pipedrive.com/oauth/authorize?x=1", expires_at: "2026-12-05T10:00:00Z" });
    await startCrmConnect("tok", T, "pipedrive", "eu");
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/pipedrive/connect/start`, "tok", { method: "POST" });
  });
  it("Salesforce 'my address is different': the org's own *.my.salesforce.com page (also develop and sandbox) is followed, nothing near it", () => {
    for (const host of ["acme.my.salesforce.com", "acme-corp.my.salesforce.com", "acme.develop.my.salesforce.com", "acme--uat.sandbox.my.salesforce.com"]) expect(crmAuthorizeUrl("salesforce", `https://${host}/services/oauth2/authorize?x=1`), host).not.toBeNull();
    for (const evil of ["https://my.salesforce.com/services/oauth2/authorize?x=1", "https://acme.my.salesforce.com.evil.example/services/oauth2/authorize?x=1", "https://acme.my.salesforce.evil/services/oauth2/authorize?x=1", "https://acme.evil.my.salesforce.com.x/services/oauth2/authorize?x=1", "https://a.b.c.my.salesforce.com/services/oauth2/authorize?x=1", "https://acme.my.salesforce.com/other?x=1", "http://acme.my.salesforce.com/services/oauth2/authorize?x=1", "https://acme.my.salesforce.com:444/services/oauth2/authorize?x=1"]) expect(crmAuthorizeUrl("salesforce", evil), evil).toBeNull();
    expect(crmAuthorizeUrl("zoho_crm", "https://acme.my.salesforce.com/services/oauth2/authorize?x=1")).toBeNull();
  });
  it("sends {variant: my_domain, host} for Salesforce only, with the address as the shop pasted it; a host never goes with any other choice or tool", async () => {
    request.mockResolvedValue({ authorize_url: "https://acme.my.salesforce.com/services/oauth2/authorize?x=1", expires_at: "2026-12-05T10:00:00Z" });
    await startCrmConnect("tok", T, "salesforce", "my_domain", "  https://acme.my.salesforce.com/lightning/page/home ");
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/salesforce/connect/start`, "tok", { method: "POST", body: JSON.stringify({ variant: "my_domain", host: "https://acme.my.salesforce.com/lightning/page/home" }) });
    await startCrmConnect("tok", T, "salesforce", "sandbox", "acme.my.salesforce.com"); // a host with another choice: not sent
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/salesforce/connect/start`, "tok", { method: "POST", body: JSON.stringify({ variant: "sandbox" }) });
    await startCrmConnect("tok", T, "salesforce", undefined, "acme.my.salesforce.com");
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/salesforce/connect/start`, "tok", { method: "POST" });
    request.mockResolvedValue({ authorize_url: "https://app.hubspot.com/oauth/authorize?x=1", expires_at: "2026-12-05T10:00:00Z" });
    await startCrmConnect("tok", T, "hubspot", "my_domain", "acme.my.salesforce.com"); // not HubSpot's choice
    expect(request).toHaveBeenLastCalledWith(`/v1/tenants/${T}/connectors/crm/hubspot/connect/start`, "tok", { method: "POST" });
  });
});
