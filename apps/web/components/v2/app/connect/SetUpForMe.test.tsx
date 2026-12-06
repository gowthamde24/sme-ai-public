import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { SetupAnswer } from "@/app/app/tenants/[tenantId]/support-request-actions";

import { appDict } from "@/i18n/app";
import { SETUP_TOOLS, setupHref, setupName } from "@/lib/connectors/setup-help";

import { SetUpForMe, type SetupBox } from "./SetUpForMe";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("crm.setup.")));

describe("Have us set it up: one plain link to our support chat, the tool named from a closed list", () => {
  it("is one link in its own tab that opens the support chat for the tool", () => {
    render(<SetUpForMe tool="hubspot" words={words} />);
    const link = screen.getByRole("link", { name: /Have us set it up/ });
    expect(link).toHaveAttribute("href", "/app/support/whatsapp?page=connectors&tool=hubspot");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(link).toHaveAccessibleName("Have us set it up (Opens WhatsApp with a message to us.)");
    expect(link.className).toContain("min-h-11");
  });
  it("a tool that is not on the list opens the plain support chat, and a made-up name never reaches the address", () => {
    for (const bad of ["<script>", "hubspot&text=x", "constructor", "__proto__", ""]) {
      expect(setupHref(bad), bad).toBe("/app/support/whatsapp?page=connectors");
      expect(setupName(bad), bad).toBeNull();
    }
    expect(setupName(null)).toBeNull();
    expect(setupName("pipedrive")).toBe("Pipedrive");
  });
  it("every tool the Connect page can show is on the list", () => {
    for (const k of ["hubspot", "zoho_crm", "salesforce", "pipedrive", "freshsales", "leadsquared", "selldo", "kylas", "bitrix24", "airtable", "notion", "google_sheets", "sheet", "form", "facebook", "whatsapp", "google_ads", "indiamart", "portals", "files", "missed_calls", "click_whatsapp", "google_calendar", "calendly", "calcom"]) expect(SETUP_TOOLS, k).toHaveProperty(k);
  });
});

describe("Have us set it up, with the API's request route: a small box that stores ONE request", () => {
  const boxWith = (answer: SetupAnswer, byTool: SetupBox["byTool"] = {}): SetupBox & { send: ReturnType<typeof vi.fn> } => ({ send: vi.fn(async () => answer), byTool });
  const allWords = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^crm\.(setup|fail)\./.test(k)));
  const draw = (box: SetupBox | null, tool = "hubspot") => render(<SetUpForMe tool={tool} words={allWords} box={box} />);
  const openBox = () => fireEvent.click(screen.getByRole("button", { name: "Have us set it up" }));

  it("is a button (not a link) that opens a small box with ONE optional field of at most 300 letters", () => {
    draw(boxWith({ ok: true, exists: false }));
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.queryByLabelText(/Anything we should know/)).toBeNull();
    openBox();
    const note = screen.getByLabelText("Anything we should know? (optional)") as HTMLTextAreaElement;
    expect(note.maxLength).toBe(300);
    expect(screen.getByText(/Your name and phone number we already have/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText(/Anything we should know/)).toBeNull();
  });
  it("sends the request (the note only when there is one), then says it plainly and the button is gone", async () => {
    const box = boxWith({ ok: true, exists: false });
    draw(box);
    openBox();
    fireEvent.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Thank you. We have your request and our team will contact you.");
    expect(box.send).toHaveBeenCalledWith("hubspot", undefined);
    expect(screen.queryByRole("button", { name: "Have us set it up" })).toBeNull();
    cleanup();
    const second = boxWith({ ok: true, exists: false });
    draw(second);
    openBox();
    fireEvent.change(screen.getByLabelText(/Anything we should know/), { target: { value: "  call after 5 pm  " } });
    fireEvent.click(screen.getByRole("button", { name: "Send request" }));
    await waitFor(() => expect(second.send).toHaveBeenCalledWith("hubspot", "call after 5 pm"));
  });
  it("a tool that already has an open request says 'We already have your request.'", async () => {
    draw(boxWith({ ok: true, exists: true }));
    openBox();
    fireEvent.click(screen.getByRole("button", { name: "Send request" }));
    expect(await screen.findByRole("status")).toHaveTextContent("We already have your request.");
  });
  it("each refusal is one plain sentence and the box stays open to try again: too many asks, a note with an ID or health word, anything else", async () => {
    for (const [error, sentence] of [["rate_limited", "You have asked a few times, we have your requests."], ["sensitive", "Please leave out ID numbers, card numbers and health details."], ["invalid", "That did not work. Try again in a minute."], ["down", "That did not work. Try again in a minute."], ["forbidden", "Only the Owner and Admins can do this."]] as const) {
      cleanup();
      draw(boxWith({ ok: false, error }));
      openBox();
      fireEvent.click(screen.getByRole("button", { name: "Send request" }));
      expect(await screen.findByRole("alert"), error).toHaveTextContent(sentence);
      expect(screen.getByRole("button", { name: "Send request" })).toBeEnabled();
    }
  });
  it("when the API says it does not have the route (404), the card keeps the plain support chat link", async () => {
    draw(boxWith({ ok: false, error: "unavailable" }), "salesforce");
    openBox();
    fireEvent.click(screen.getByRole("button", { name: "Send request" }));
    const link = await screen.findByRole("link", { name: /Have us set it up/ });
    expect(link).toHaveAttribute("href", "/app/support/whatsapp?page=connectors&tool=salesforce");
  });
  it("an open request says 'Requested', a finished one 'Set up by us', instead of the button; the page's own ids are matched (sheet is sheets)", () => {
    draw(boxWith({ ok: true, exists: false }, { hubspot: "open" }));
    expect(screen.getByRole("status")).toHaveTextContent("Requested. Our team will contact you.");
    expect(screen.queryByRole("button")).toBeNull();
    cleanup();
    draw(boxWith({ ok: true, exists: false }, { zoho_crm: "done" }), "zoho_crm");
    expect(screen.getByText("Set up by us.")).toBeInTheDocument();
    cleanup();
    draw(boxWith({ ok: true, exists: false }, { sheets: "open" }), "sheet");
    expect(screen.getByRole("status")).toHaveTextContent("Requested.");
  });
  it("a tool that is not on the API's list keeps the plain link even where the box exists", () => {
    draw(boxWith({ ok: true, exists: false }), "something_new");
    expect(screen.getByRole("link", { name: /Have us set it up/ })).toBeInTheDocument();
  });
});
