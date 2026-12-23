import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appT } from "@/i18n/app";
import type { Activation } from "@/lib/packs/activation";

import { ActivationCard } from "./ActivationCard";
import { ExampleBanner, ExampleResult } from "./ExampleBanner";
import { ProfileStep } from "./ProfileStep";

const t = appT("en");
const base = "/app/tenants/T";
afterEach(cleanup);

const step = (id: string, state: "done" | "todo" | "unavailable", href: string | null = `/${id}`) => ({ id, check: "business_profile" as const, title: `Title ${id}`, hint: `Hint ${id}`, state, href });
const act = (steps: Activation["steps"]): Activation => ({ steps, done: steps.filter((s) => s.state === "done").length, total: steps.length, next: steps.find((s) => s.state === "todo") ?? null });

describe("the activation card: putting a step away", () => {
  it('has "Hide for now" on each step still to do (not on done ones) when it is given the action, and none without it', () => {
    const hide = vi.fn(async () => {});
    const a = act([step("a", "done"), step("b", "todo")]);
    const { rerender } = render(<ActivationCard base={base} t={t} activation={a} />);
    expect(screen.queryByRole("button", { name: "Hide for now" })).toBeNull();
    rerender(<ActivationCard base={base} t={t} activation={a} hide={hide} />);
    expect(screen.getAllByRole("button", { name: "Hide for now" })).toHaveLength(1);
    expect((document.querySelector('li[data-step="b"] input[name="step"]') as HTMLInputElement).value).toBe("b");
  });
  it("in Settings a step that is put away is marked and has the way back", () => {
    render(<ActivationCard base={base} t={t} activation={act([step("b", "todo")])} hide={vi.fn(async () => {})} hidden={["b"]} />);
    expect(screen.getByText("Hidden from Today")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show on Today" })).toBeInTheDocument();
    expect((document.querySelector('li[data-step="b"] input[name="do"]') as HTMLInputElement).value).toBe("show");
  });
});

describe("the activation card on Today", () => {
  it("lists the steps with their real state: done is struck through, to do is a link with its hint, not available yet is plain text", () => {
    render(<ActivationCard base={base} t={t} activation={act([step("a", "done"), step("b", "todo"), step("c", "unavailable", null)])} />);
    expect(screen.getByText("1 of 3 done")).toBeInTheDocument();
    const items = screen.getAllByRole("listitem");
    expect(items.map((li) => li.getAttribute("data-state"))).toEqual(["done", "todo", "unavailable"]);
    expect(within(items[0]).queryByRole("link")).toBeNull();
    expect(within(items[1]).getByRole("link")).toHaveAttribute("href", `${base}/b`);
    expect(within(items[1]).getByText("Hint b")).toBeInTheDocument();
    expect(within(items[2]).getByText("Not available yet")).toBeInTheDocument();
    expect(within(items[2]).queryByRole("link")).toBeNull();
    expect(screen.getByRole("link", { name: "Continue" })).toHaveAttribute("href", `${base}/b`);
  });
  it("on Today, with five or more steps done, it is ONE row: title, 'N of M done' and Continue; Settings keeps listing the steps", () => {
    const steps = [step("a", "done"), step("b", "done"), step("c", "done"), step("d", "done"), step("e", "done"), step("f", "todo")];
    const { rerender } = render(<ActivationCard collapse base={base} t={t} activation={act(steps)} />);
    const row = document.querySelector('[data-start="card"]') as HTMLElement;
    expect(row).toHaveAttribute("data-collapsed", "true");
    expect(row).toHaveTextContent("Finish setup");
    expect(row).toHaveTextContent("5 of 6 done");
    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
    expect(screen.getByRole("link", { name: "Continue" })).toHaveAttribute("href", `${base}/f`);
    rerender(<ActivationCard base={base} t={t} activation={act(steps)} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(6);
    rerender(<ActivationCard collapse base={base} t={t} activation={act([step("a", "done"), step("b", "todo")])} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });
  it("is gone when every step is done (activated), and when there are no steps", () => {
    const { container, rerender } = render(<ActivationCard base={base} t={t} activation={act([step("a", "done")])} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<ActivationCard base={base} t={t} activation={act([])} />);
    expect(container).toBeEmptyDOMElement();
  });
  it("has no Continue button when only steps without a screen are left", () => {
    render(<ActivationCard base={base} t={t} activation={act([step("a", "done"), step("c", "unavailable", null)])} />);
    expect(screen.queryByRole("link", { name: "Continue" })).toBeNull();
  });
});

describe("the example-data banner", () => {
  const actions = () => ({ load: vi.fn(async () => undefined), remove: vi.fn(async () => undefined) });
  it("is ONE slim line (no card): offers one button to load the sample when the server says it can", () => {
    const a = actions();
    render(<ExampleBanner state="available" notice={null} load={a.load} remove={a.remove} t={t} />);
    expect(screen.getByRole("heading", { name: "See how it works with example data" })).toBeInTheDocument();
    expect(document.querySelector('[data-example="available"]')!.className).not.toContain("border");
    expect(screen.getByRole("button", { name: "Load example data" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Remove/ })).toBeNull();
  });
  it("when the sample is loaded it says so and offers removal behind one confirming press", () => {
    const a = actions();
    render(<ExampleBanner state="loaded" notice="loaded" load={a.load} remove={a.remove} t={t} />);
    expect(screen.getByRole("heading", { name: "You are looking at example data" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Example data loaded.");
    expect(screen.queryByRole("button", { name: "Load example data" })).toBeNull();
    expect(screen.getByText("Remove example data").closest("details")!.open).toBe(false);
    expect(screen.getByText("This removes only the example rows. Your own work stays.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yes, remove the example data" })).toBeInTheDocument();
  });
  it("says plainly when it is not available or failed, and what stayed when some example rows were already used", () => {
    const a = actions();
    const { rerender } = render(<ExampleBanner state="available" notice={null} load={a.load} remove={a.remove} t={t} />);
    rerender(<ExampleBanner state="available" notice="unavailable" load={a.load} remove={a.remove} t={t} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Example data is not available yet.");
    rerender(<ExampleBanner state="available" notice="failed" load={a.load} remove={a.remove} t={t} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Could not do that. Try again.");
    rerender(<ExampleBanner state="available" notice="removed" load={a.load} remove={a.remove} t={t} />);
    expect(screen.getByRole("status")).toHaveTextContent("Example data removed.");
    rerender(<ExampleBanner state="available" notice="removed" kept={3} load={a.load} remove={a.remove} t={t} />);
    expect(screen.getByRole("status")).toHaveTextContent("3 example rows stay because you have used them.");
  });
  it("offers 'Remove and load it again' next to the removal only when a reset is given, and says when it was done", () => {
    const a = actions();
    const reset = vi.fn(async () => undefined);
    const { rerender } = render(<ExampleBanner state="loaded" notice={null} load={a.load} remove={a.remove} t={t} />);
    expect(screen.queryByRole("button", { name: "Remove and load it again" })).toBeNull();
    rerender(<ExampleBanner state="loaded" notice="reset" load={a.load} remove={a.remove} reset={reset} t={t} />);
    expect(screen.getByRole("button", { name: "Remove and load it again" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yes, remove the example data" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Example data removed and loaded again.");
    rerender(<ExampleBanner state="loaded" notice="reset" kept={2} load={a.load} remove={a.remove} reset={reset} t={t} />);
    expect(screen.getByRole("status")).toHaveTextContent("2 example rows stayed as they were because you have used them.");
  });
  it("the result alone (Today, when the banner is gone after a Remove): the removed / kept line with no Load offer and no heading", () => {
    const { rerender, container } = render(<ExampleResult notice="removed" kept={3} t={t} />);
    expect(screen.getByRole("status")).toHaveTextContent("3 example rows stay because you have used them.");
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.queryByRole("heading")).toBeNull();
    rerender(<ExampleResult notice="removed" t={t} />);
    expect(screen.getByRole("status")).toHaveTextContent("Example data removed.");
    rerender(<ExampleResult notice={null} t={t} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("the business name and city question", () => {
  const words = { "start.profile.title": "Your business", "start.profile.name": "Business name", "start.profile.town": "City or town", "start.profile.town.help": "Help", "start.profile.save": "Save", "start.profile.saved": "Saved.", "start.profile.err.invalid": "Give a name and a city.", "start.profile.err.role": "Only the owner.", "start.profile.err.failed": "Could not save.", "start.back": "Back to Today" };
  it("asks exactly two things, starts from what the business has, and saves them with one press", async () => {
    const action = vi.fn(async () => ({ ok: true as const }));
    render(<ProfileStep action={action} words={words} name="My business" town="" backHref={base} />);
    expect(screen.getAllByRole("textbox")).toHaveLength(2);
    expect(screen.getByLabelText("Business name")).toHaveValue("My business");
    expect(screen.getByLabelText("City or town")).toHaveValue("");
    fireEvent.change(screen.getByLabelText("Business name"), { target: { value: "Pavers Corner" } });
    fireEvent.change(screen.getByLabelText("City or town"), { target: { value: "Guntur" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Saved."));
    const sent = (action.mock.calls[0] as unknown as [unknown, FormData])[1];
    expect([sent.get("name"), sent.get("town")]).toEqual(["Pavers Corner", "Guntur"]);
    expect(screen.getByRole("link", { name: "Back to Today" })).toHaveAttribute("href", base);
  });
  it("shows the sentence of a refusal and no way back", async () => {
    const action = vi.fn(async () => ({ ok: false as const, error: "role" as const }));
    render(<ProfileStep action={action} words={words} name="A" town="Bb" backHref={base} />);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the owner.");
    expect(screen.queryByRole("link", { name: "Back to Today" })).toBeNull();
  });
});
