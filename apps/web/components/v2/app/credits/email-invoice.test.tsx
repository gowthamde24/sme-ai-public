import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { InvoiceMailReply } from "@/lib/api/credits";

import { EmailInvoiceButton } from "./EmailInvoiceButton";

const W = appDict("en") as Record<string, string>;
afterEach(() => cleanup());
const press = async (reply: InvoiceMailReply) => {
  render(<EmailInvoiceButton words={W} send={vi.fn(async () => reply)} />);
  fireEvent.click(screen.getByRole("button", { name: "E-mail me this invoice" }));
};

describe("E-mail me this invoice (C1's invoice-and-receipt.md)", () => {
  it("says it was sent, and how many more times it can be", async () => {
    await press({ ok: true, resendsLeft: 2 });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Sent to your e-mail address. You can send it 2 more times."));
  });
  it("sent with no count says only that it was sent", async () => {
    await press({ ok: true, resendsLeft: null });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Sent to your e-mail address."));
  });
  it("the limit and 'mail not available' point to the PDF; other refusals are closed sentences", async () => {
    await press({ ok: false, error: "limit" });
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Download the PDF instead."));
    cleanup();
    await press({ ok: false, error: "unavailable" });
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("E-mail is not available just now. Download the PDF instead."));
    cleanup();
    await press({ ok: false, error: "forbidden" });
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Only the owner or an admin can e-mail an invoice."));
  });
});
