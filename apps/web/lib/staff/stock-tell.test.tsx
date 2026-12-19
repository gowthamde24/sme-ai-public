import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const controlAction = vi.fn();
vi.mock("@/app/staff/control-actions", () => ({ controlAction: (...a: unknown[]) => controlAction(...a) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }), usePathname: () => "/staff/numbers" }));
vi.mock("next/dynamic", async () => { const m = await import("@/components/v2/app/staff/control-dialog"); return { default: () => m.ControlDialog }; });
const apiRequest = vi.fn();
vi.mock("@/lib/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/client")>()), apiRequest: (...a: unknown[]) => apiRequest(...a) }));

import { WaitingForNumbers } from "@/components/v2/app/staff/WaitingForNumbers";
import { ApiRequestError } from "@/lib/api/client";

import { apiControl, sampleControl, stockTellNote } from "./controls";
import { parseWaiting, sampleWaitingJson } from "./numbers";
import { failureOf } from "./source";

const T = "22222222-2222-4222-8222-222222222222";
const reason = { code: "customer_asked", text: "VoiceLink has mobile numbers again" };
afterEach(() => {
  cleanup();
  apiRequest.mockReset();
  controlAction.mockReset();
});

describe("tell waiting businesses now (C1's PR-12)", () => {
  it("reads the waiting list; a bad row is left out", () => {
    expect(parseWaiting({ items: [...sampleWaitingJson().items, { tenant_id: "x", business_name: "Bad" }] })).toEqual([{ tenantId: T, name: "Sri Lakshmi Silks", askedAt: "2026-12-18T09:30:00Z" }]);
  });

  it("the answer in one sentence: a dry run says nothing was sent", async () => {
    expect(stockTellNote({ dry_run: true, would_tell: 2, emails: ["s***@gmail.com", "r***@yahoo.com"], sent: 0 })).toBe("Not sent: sending is switched off. It would write to 2 addresses (s***@gmail.com, r***@yahoo.com). The business stays waiting.");
    expect(stockTellNote({ dry_run: false, would_tell: 1, emails: ["s***@gmail.com"], sent: 1 })).toBe("Sent to 1 address (s***@gmail.com). The business is no longer waiting.");
    apiRequest.mockResolvedValue({ dry_run: true, would_tell: 1, emails: [], sent: 0 });
    const done = await apiControl("tok", { kind: "stock_tell", tenantId: T }, reason);
    expect(apiRequest).toHaveBeenCalledWith(`/v1/admin/businesses/${T}/numbers/stock-tell`, "tok", { method: "POST", body: JSON.stringify({ reason_code: "customer_asked", reason_text: "VoiceLink has mobile numbers again" }) });
    expect(done.note).toMatch(/^Not sent/);
  });

  it("owner and support; finance cannot; the mail refusals have their own words", () => {
    expect(() => sampleControl({ kind: "stock_tell", tenantId: T }, reason, "support", () => null)).not.toThrow();
    expect(() => sampleControl({ kind: "stock_tell", tenantId: T }, reason, "finance", () => null)).toThrow();
    expect(failureOf(new ApiRequestError(409, "no_email", "x"))).toBe("no_email");
    expect(failureOf(new ApiRequestError(503, "mail_unavailable", "x"))).toBe("mail_unavailable");
    expect(failureOf(new ApiRequestError(502, "mail_failed", "x"))).toBe("mail_failed");
  });

  it("the card: the button for Owner or Support; the done step shows the sentence", async () => {
    controlAction.mockResolvedValue({ ok: true, data: { controls: null, note: "Not sent: sending is switched off. It would write to 1 address. The business stays waiting." } });
    const items = parseWaiting(sampleWaitingJson());
    const ro = render(<WaitingForNumbers items={items} can={false} />);
    expect(ro.container.querySelector('[data-part="stock-tell"]')).toBeNull();
    cleanup();
    render(<WaitingForNumbers items={items} can />);
    fireEvent.click(document.querySelector('[data-part="stock-tell"]') as HTMLElement);
    await screen.findByRole("dialog");
    fireEvent.click(document.querySelector('input[type="radio"][value="customer_asked"]') as HTMLElement);
    fireEvent.change(document.querySelector("textarea") as HTMLElement, { target: { value: "VoiceLink has mobile numbers again" } });
    fireEvent.submit(document.querySelector('[data-part="control-form"]') as HTMLElement);
    await waitFor(() => expect(document.querySelector('[data-part="done-note"]')).toHaveTextContent("Not sent: sending is switched off."));
  });
});
