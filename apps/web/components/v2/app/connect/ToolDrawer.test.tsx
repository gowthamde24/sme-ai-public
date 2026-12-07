import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Card } from "@/lib/api/crm-push";
import { SAMPLE_PAGE } from "@/lib/crm-push/sample";

import type { ConnectorActions } from "../connectors/actions";
import { ToolDrawer } from "./ToolDrawer";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), replace: vi.fn(), push }) }));
beforeEach(() => push.mockReset());
afterEach(() => {
  cleanup();
  document.body.style.overflow = "";
});
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^(crm|cx\.drawer|apierr)\./.test(k)));
const actions = (over: Partial<ConnectorActions> = {}): ConnectorActions => ({ connect: vi.fn(), change: vi.fn(), disconnect: vi.fn(), test: vi.fn(), log: vi.fn(), retry: vi.fn(), pull: vi.fn(), readNow: vi.fn(), send: vi.fn(), start: vi.fn(), finish: vi.fn(), ...over });
const hubspot = SAMPLE_PAGE.items.find((c) => c.type === "hubspot") as Card;
const CLOSE = "/app/tenants/T/lead-sources";
const draw = (card = hubspot, a = actions()) => render(<ToolDrawer words={words} title={card.label} card={card} events={SAMPLE_PAGE.events} actions={a} readOnly={false} setup={null} closeHref={CLOSE} />);

describe("a tool's card in place over the Connect list", () => {
  it("is a dialog named after the tool that holds exactly that one card, open, with no Open/Close toggle of its own and a Close that goes back to the list", () => {
    draw();
    const dialog = screen.getByRole("dialog", { name: "HubSpot" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog.querySelectorAll('[data-part="connector"]')).toHaveLength(1);
    expect(within(dialog).getByText("Connected")).toBeInTheDocument(); // the card's own state line
    expect(dialog.querySelector('[data-part="connector-panel"]')).not.toBeNull(); // open
    expect(within(dialog).queryByRole("button", { name: /^(Open|Close)$/ })).toBeNull();
    expect(within(dialog).getByRole("link", { name: "Close" })).toHaveAttribute("href", CLOSE);
  });
  it("takes the focus in, keeps the page behind from scrolling while it is open (and gives that back), and Escape returns to the list", () => {
    const { unmount } = draw();
    expect(screen.getByRole("link", { name: "Close" })).toHaveFocus();
    expect(document.body.style.overflow).toBe("hidden");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(push).toHaveBeenCalledWith(CLOSE);
    unmount();
    expect(document.body.style.overflow).toBe("");
  });
  it("the card works inside it: the actions it was given are the ones it calls (a test of the connection here)", async () => {
    const test = vi.fn(async () => ({ ok: true as const, result: { ok: true, reason: null } }) as never);
    draw(hubspot, actions({ test }));
    fireEvent.click(await screen.findByRole("button", { name: /Test the connection|Test connection|Send a test/i }));
    await waitFor(() => expect(test).toHaveBeenCalledWith("hubspot"));
  });
});
