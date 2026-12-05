import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

import { appDict } from "@/i18n/app";
import type { CrmReturn } from "@/lib/connectors/crm-return";

import type { ConnectorActions } from "./actions";
import { OauthReturn } from "./OauthReturn";

afterEach(cleanup);
beforeEach(() => vi.clearAllMocks());
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("crm.")));
const PATH = "/app/tenants/T/connectors";
const draw = (back: CrmReturn, finish: ConnectorActions["finish"], readOnly = false) => render(<OauthReturn words={words} back={back} finish={finish} path={PATH} readOnly={readOnly} />);
const ready: CrmReturn = { connector: "zoho_crm", result: "ready", ticket: "abc123DEF456" };
const conn = { id: "c" } as never;

describe("the line at the top of the Connectors page when Zoho or Salesforce has sent the person back", () => {
  it("ready: saves the connection with the ticket once, says it is connected, cleans the address and refreshes the cards", async () => {
    const finish = vi.fn(async () => ({ ok: true as const, connection: conn }));
    draw(ready, finish);
    expect(screen.getByRole("status")).toHaveTextContent("Connecting Zoho…");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Zoho is connected."));
    expect(finish).toHaveBeenCalledTimes(1);
    expect(finish).toHaveBeenCalledWith("zoho_crm", "abc123DEF456");
    expect(router.replace).toHaveBeenCalledWith(PATH);
    expect(router.refresh).toHaveBeenCalled();
  });
  it("a used or old ticket says to press Connect again; a refusal of the second step says so", async () => {
    draw(ready, vi.fn(async () => ({ ok: false as const, error: "ticket_invalid" as const })));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("That took too long. Press Connect with Zoho again."));
    cleanup();
    draw({ ...ready, connector: "salesforce" }, vi.fn(async () => ({ ok: false as const, error: "mfa" as const })));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Confirm your sign-in code first, then try again."));
  });
  it("cancelled, expired, error and invalid are said in one plain sentence each, nothing is saved, the address is cleaned", () => {
    const finish = vi.fn();
    const say = (result: CrmReturn["result"]) => {
      cleanup();
      draw({ connector: "salesforce", result, ticket: null }, finish);
      return screen.getByRole("status").textContent;
    };
    expect(say("denied")).toBe("You cancelled, so nothing was connected.");
    expect(say("expired")).toBe("That took too long. Press Connect with Salesforce again.");
    expect(say("error")).toContain("Something went wrong, nothing was connected.");
    expect(say("invalid")).toContain("Something went wrong, nothing was connected.");
    expect(finish).not.toHaveBeenCalled();
    expect(router.replace).toHaveBeenCalledWith(PATH);
  });
  it("the review sample (read only) saves nothing", () => {
    const finish = vi.fn();
    draw(ready, finish, true);
    expect(finish).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent(/Something went wrong/);
  });
});
