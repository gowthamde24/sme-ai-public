import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MetaOutcome } from "@/lib/sources/types";

import type { CardsBody, CardsPost } from "../lead-desk/cards-post";
import { makeT } from "../words";
import { FacebookSteps, outcomeResult } from "./FacebookSteps";
import { FormSteps } from "./FormSteps";
import { Step, Steps, StepScreen } from "./steps";
import { WhatsAppSteps } from "./WhatsAppSteps";

afterEach(cleanup);
const sent = (reply: (b: CardsBody) => unknown) => {
  const calls: CardsBody[] = [];
  const post = (async (b: CardsBody) => {
    calls.push(b);
    return reply(b);
  }) as unknown as CardsPost;
  return { calls, post };
};

describe("the step pieces", () => {
  it("a numbered list: the step you are on is open, the others only a heading", () => {
    render(
      <Steps>
        <Step n={1} title="Share" state="done" />
        <Step n={2} title="Add" state="now">
          <button type="button">Do it</button>
        </Step>
        <Step n={3} title="Test" state="later">
          <button type="button">Hidden</button>
        </Step>
      </Steps>,
    );
    expect(screen.getByText("Done")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Do it" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Hidden" })).toBeNull();
    expect(document.querySelector("[aria-current=step]")?.textContent).toContain("Add");
  });
  it("the screen has the way back, the title and the side notes", () => {
    render(<StepScreen base="/app/tenants/T" title="Google Sheet" sub="Leads" aside={["One note", "Two note"]}>body</StepScreen>);
    expect(screen.getByRole("link", { name: /Connect your tools/ })).toHaveAttribute("href", "/app/tenants/T/lead-sources");
    expect(screen.getByRole("heading", { name: "Google Sheet" })).toBeInTheDocument();
    expect(screen.getByText("Two note")).toBeInTheDocument();
  });
});

describe("FormSteps", () => {
  it("makes the address once (with the tick), shows the snippet to copy, then Test it says a marked lead arrived", async () => {
    const { calls, post } = sent((b) => {
      if (b.op === "connect") return { ok: true, data: null };
      if (b.op === "website") return { ok: true, data: { snippet: "<form>...</form>", formLink: null, webhookUrl: null } };
      if (b.op === "test") return { ok: true, data: { result: "lead_created", message: "", leadId: null, portal: null } };
      return { ok: false, error: "down" };
    });
    render(<FormSteps endpoint="/e" connected={false} consentTick post={post} />);
    const get = screen.getByRole("button", { name: "Get the snippet" });
    expect(get).toBeDisabled(); // the tick comes first
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(get);
    await screen.findByDisplayValue("<form>...</form>");
    expect(calls.map((c) => c.op)).toEqual(["connect", "website"]);
    expect(calls[0]).toMatchObject({ card: "website", consentConfirmed: true });
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Test it" }));
    const result = await screen.findByRole("status");
    expect(result).toHaveTextContent("Test lead arrived");
    expect(calls.at(-1)).toMatchObject({ op: "test", card: "website" });
  });
  it("an already connected form shows its snippet at once; a failed test says nothing arrived and why", async () => {
    const { post } = sent((b) => (b.op === "website" ? { ok: true, data: { snippet: "S", formLink: null, webhookUrl: null } } : { ok: false, error: "slow" }));
    render(<FormSteps endpoint="/e" connected consentTick={false} post={post} />);
    await screen.findByDisplayValue("S");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Test it" }));
    const result = await screen.findByRole("status");
    expect(result).toHaveTextContent("Nothing arrived yet");
    expect(result).toHaveTextContent("They are slow right now. We will try again.");
  });
});

describe("FacebookSteps", () => {
  const pages = [{ id: "1", name: "Sri Varnika Silks", selected: false }, { id: "2", name: "Other page", selected: false }];
  it("step 1 offers Continue with Facebook (after the tick) and goes to Facebook's address", async () => {
    const assign = vi.fn();
    Object.defineProperty(window, "location", { value: { assign }, writable: true });
    const { calls, post } = sent(() => ({ ok: true, data: "https://www.facebook.com/dialog/oauth?x=1" }));
    render(<FacebookSteps endpoint="/e" connected={false} consentTick returned={null} post={post} />);
    const go = screen.getByRole("button", { name: "Continue with Facebook" });
    expect(go).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(go);
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://www.facebook.com/dialog/oauth?x=1"));
    expect(calls[0]).toEqual({ op: "meta_connect", consentConfirmed: true });
  });
  it("coming back signed in: lists the pages, choosing one goes to Test it, which says what was kept", async () => {
    const { calls, post } = sent((b) => {
      if (b.op === "meta_pages") return { ok: true, data: pages };
      if (b.op === "meta_select") return { ok: true, data: null };
      if (b.op === "meta_fetch") return { ok: true, data: { forms: 1, found: 3, added: 3, already: 0, outcome: { queued: 3, pending: 0, stored: 3, skipped: { no_contact: 0, invalid: 0, other: 0 }, summary: "all_stored", reason: null } } };
      return { ok: false, error: "down" };
    });
    render(<FacebookSteps endpoint="/e" connected={false} consentTick={false} returned="connected" post={post} />);
    const row = (await screen.findByText("Sri Varnika Silks")).closest("li") as HTMLElement;
    fireEvent.click(within(row).getByRole("button", { name: "Next" }));
    await waitFor(() => expect(calls.some((c) => c.op === "meta_select")).toBe(true));
    fireEvent.click(await screen.findByRole("button", { name: "Test it" }));
    const result = await screen.findByRole("status");
    expect(result).toHaveTextContent("Test lead arrived");
    expect(result).toHaveTextContent("3");
  });
  it("a Page already chosen opens straight on Test it; a failed sign-in says why in the old card's words", async () => {
    const { post } = sent((b) => (b.op === "meta_pages" ? { ok: true, data: [{ ...pages[0], selected: true }] } : { ok: false, error: "down" }));
    render(<FacebookSteps endpoint="/e" connected consentTick={false} returned={null} post={post} />);
    expect(await screen.findByRole("button", { name: "Test it" })).toBeInTheDocument();
    cleanup();
    render(<FacebookSteps endpoint="/e" connected={false} consentTick={false} returned="denied" post={post} />);
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
  it("outcomeResult: leads kept is a Test lead that arrived; nothing kept says nothing arrived and why", () => {
    const t = makeT();
    const o = (over: Partial<MetaOutcome>): MetaOutcome => ({ queued: 2, pending: 0, stored: 0, skipped: { no_contact: 2, invalid: 0, other: 0 }, summary: "none_stored", reason: "no_contact", ...over });
    expect(outcomeResult(t, o({ summary: "all_stored", stored: 2, skipped: { no_contact: 0, invalid: 0, other: 0 }, reason: null }), null)).toMatchObject({ ok: true, title: "Test lead arrived" });
    expect(outcomeResult(t, o({}), null)).toMatchObject({ ok: false, title: "Nothing arrived yet" });
    expect(outcomeResult(t, null, null)).toBeNull();
  });
});

describe("WhatsAppSteps", () => {
  it("one step that leads to Integrations", () => {
    render(<WhatsAppSteps base="/app/tenants/T" />);
    expect(screen.getByRole("link", { name: "Open WhatsApp setup" })).toHaveAttribute("href", "/app/tenants/T/integrations");
  });
});
