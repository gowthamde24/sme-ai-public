import { describe, expect, it } from "vitest";

import { readCrmReturn } from "./crm-return";

const T = "abc123DEF456";
describe("the Connectors page reads Zoho's or Salesforce's return from the address, strictly", () => {
  it("is nothing on a normal visit, or for a connector that is not ours", () => {
    expect(readCrmReturn({})).toBeNull();
    expect(readCrmReturn({ result: "ready", ticket: T })).toBeNull();
    expect(readCrmReturn({ crm: "freshsales", result: "ready", ticket: T })).toBeNull();
  });
  it("reads the connector, the word, and the ticket only with ready", () => {
    expect(readCrmReturn({ crm: "zoho_crm", result: "ready", ticket: T })).toEqual({ connector: "zoho_crm", result: "ready", ticket: T });
    expect(readCrmReturn({ crm: "salesforce", result: "denied", ticket: T })).toEqual({ connector: "salesforce", result: "denied", ticket: null });
    expect(readCrmReturn({ crm: "zoho_crm", result: "expired" })).toEqual({ connector: "zoho_crm", result: "expired", ticket: null });
  });
  it("reads HubSpot's and Pipedrive's return the same way", () => {
    expect(readCrmReturn({ crm: "hubspot", result: "ready", ticket: T })).toEqual({ connector: "hubspot", result: "ready", ticket: T });
    expect(readCrmReturn({ crm: "pipedrive", result: "denied" })).toEqual({ connector: "pipedrive", result: "denied", ticket: null });
  });
  it("a made-up word reads as invalid; ready with no usable ticket is nothing to save (invalid)", () => {
    expect(readCrmReturn({ crm: "zoho_crm", result: "<b>hi</b>", ticket: T })).toEqual({ connector: "zoho_crm", result: "invalid", ticket: null });
    expect(readCrmReturn({ crm: "zoho_crm" })).toEqual({ connector: "zoho_crm", result: "invalid", ticket: null });
    expect(readCrmReturn({ crm: "zoho_crm", result: "ready" })).toEqual({ connector: "zoho_crm", result: "invalid", ticket: null });
    expect(readCrmReturn({ crm: "zoho_crm", result: "ready", ticket: "x y/<script>" })).toEqual({ connector: "zoho_crm", result: "invalid", ticket: null });
  });
  it("the first of a repeated word wins", () => {
    expect(readCrmReturn({ crm: ["zoho_crm", "salesforce"], result: ["ready", "denied"], ticket: [T, "zzzzzzzz"] })).toEqual({ connector: "zoho_crm", result: "ready", ticket: T });
  });
});
