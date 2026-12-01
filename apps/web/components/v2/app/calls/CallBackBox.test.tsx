import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseCallBack } from "@/lib/calls/call-back";

import { CallBackBox } from "./CallBackBox";

const W = appDict("en") as Record<string, string>;
const NUMBER = parseCallBack({ phone: "+919876543210", on_do_not_call: false, expires_at: "2026-12-15T10:00:00Z" });
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the caller's number (C1's caller-number.md)", () => {
  it("a tap-to-call link, Copy, and the line that says why it is kept and when it goes", () => {
    render(<CallBackBox words={W} value={NUMBER} todo lang="en" />);
    const link = screen.getByRole("link", { name: "Call +91 98765 43210" });
    expect(link).toHaveAttribute("href", "tel:+919876543210");
    expect(screen.getByRole("button", { name: "Copy" })).toBeInTheDocument();
    expect(screen.getByText(/Kept so you can call them back\. It is removed when you mark this done, and after 14 days \(by 15 Dec at the latest\)\./)).toBeInTheDocument();
    expect(document.querySelector('[data-part="callback-dnc"]')).toBeNull();
  });
  it("Copy puts the whole number on the clipboard and says so", async () => {
    const writeText = vi.fn(async () => {});
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    render(<CallBackBox words={W} value={NUMBER} todo lang="en" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Copied" })).toBeInTheDocument());
    expect(writeText).toHaveBeenCalledWith("+919876543210");
  });
  it("a number on the do-not-contact list gets the plain warning, and still a link", () => {
    render(<CallBackBox words={W} value={{ ...NUMBER!, onDoNotCall: true }} todo lang="en" />);
    expect(screen.getByRole("note")).toHaveTextContent("This number is on your do-not-contact list. They asked for this call, so you can call them yourself. The assistant and your campaigns will never call this number.");
    expect(screen.getByRole("link", { name: /Call/ })).toHaveAttribute("href", "tel:+919876543210");
  });
  it("no number: one line where the call raised a to-do, nothing where it did not; a field the API did not send draws nothing", () => {
    const { container, rerender } = render(<CallBackBox words={W} value={null} todo lang="en" />);
    expect(screen.getByText("No number: the caller hid it, or this is older than 14 days.")).toBeInTheDocument();
    rerender(<CallBackBox words={W} value={null} todo={false} lang="en" />);
    expect(container).toBeEmptyDOMElement();
    rerender(<CallBackBox words={W} value={undefined} todo lang="en" />);
    expect(container).toBeEmptyDOMElement();
  });
  it("the number is read left to right and never put in a heading or an alert", () => {
    render(<CallBackBox words={W} value={NUMBER} todo lang="te" />);
    expect(screen.getByText("+91 98765 43210")).toHaveAttribute("dir", "ltr");
    expect(screen.queryByRole("heading")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
