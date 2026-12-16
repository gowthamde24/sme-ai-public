import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { redirectMock } from "@/test/helpers";

const push = vi.fn();
const requireUser = vi.fn();
const fetchAccountSetup = vi.fn();
const completeSetup = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, refresh }), redirect: (to: string) => redirectMock(to) }));
const signupState = vi.fn();
vi.mock("@/lib/api/signup-open", async (orig) => ({ ...(await orig<typeof import("@/lib/api/signup-open")>()), readSignupState: () => signupState() }));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/account", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/account")>()), fetchAccountSetup: (...a: unknown[]) => fetchAccountSetup(...a) }));
vi.mock("../app/setup/actions", () => ({ completeSetup: (...a: unknown[]) => completeSetup(...a) }));
// the kinds of business come from the API (GET /v1/packs, job CK): here the real pack files through the API's shapes
const packList = vi.fn();
vi.mock("@/lib/api/pack", async (orig) => ({ ...(await orig<typeof import("@/lib/api/pack")>()), listPacks: () => packList() }));

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import type { CompleteSetupResult } from "@/lib/api/signup";

import { parsePackSummary } from "@/lib/api/pack";
import { packsWire, selectableIds } from "@/lib/packs/pack-test-kit";

import SetupPage from "./page";
import { SetupForm, type SetupWords } from "./setup-form";

const SUMMARIES = packsWire().packs.map(parsePackSummary);
const IDS = selectableIds();
const TYPE_WORDS = { label: "Business type", placeholder: "Choose or search your business type", none: "No match. Choose Other and tell us what you do.", otherAsk: "What is your business?", otherHint: "2 to 60 letters." };
const QUICK = { what: "What does your business do?", hint: "A few words, in any language.", picked: "We picked: {name}", picks: "Or pick one", more: "More types", fewer: "Hide the list" };
const words: SetupWords = { type: TYPE_WORDS, name: "Your business name", nameHelp: "Customers see this name.", language: "Which language should the app use?", submit: "Continue", error: "Something went wrong.", quick: QUICK };
const groups = [
  { key: "deep", label: "Built especially for", options: [{ id: "textiles", name: "Textiles", tagline: "Sarees" }] },
  { key: "leads", label: "Businesses with enquiries", options: [{ id: "gym", name: "Gym", tagline: "Memberships" }] },
  { key: "other", label: "Other", options: [{ id: "other", name: "Other", tagline: "Anything else" }] },
];
// a quick pick (one of the small buttons under the describe box)
const chip = (name: string) => screen.getByRole("button", { name: new RegExp(`^${name}$`) });
const pick = (name: string) => {
  fireEvent.click(chip(name));
};
const submit = () => fireEvent.submit(screen.getByRole("button", { name: "Continue" }).closest("form")!);
const name = (v: string) => fireEvent.change(screen.getByLabelText("Your business name"), { target: { value: v } });

beforeEach(() => {
  vi.clearAllMocks();
  requireUser.mockResolvedValue({ id: "u", accessToken: "t" });
  packList.mockResolvedValue(SUMMARIES);
  fetchAccountSetup.mockResolvedValue({ state: "needed", tenantId: null, businessName: "Asha Silks" });
  signupState.mockResolvedValue({ kind: "closed" });
});
afterEach(cleanup);

describe("SetupForm: only the kind of business and its name are asked", () => {
  it("sends the chosen kind, the name and the language, then goes to the app (Today)", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="te" action={action} groups={groups} />);
    expect(screen.getByRole("radio", { name: "తెలుగు" })).toBeChecked(); // the language the person is already using
    pick("Gym");
    name("  Iron Gym ");
    submit();
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app"));
    expect(action).toHaveBeenCalledWith({ businessType: "gym", language: "te", businessName: "Iron Gym" });
  });
  it("starts with the kind chosen at sign-up and needs only the name", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="en" action={action} groups={groups} remembered="textiles" />);
    expect(chip("Textiles")).toHaveAttribute("aria-pressed", "true");
    name("Asha Silks");
    submit();
    await waitFor(() => expect(action).toHaveBeenCalledWith({ businessType: "textiles", language: "en", businessName: "Asha Silks" }));
  });
  it("does not ask the kind again when sign-up knows it: it says it, with a way to change it, and only the name is asked", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={{ ...words, known: "Kind of business: {name}", change: "Change" }} lang="en" action={action} groups={groups} remembered="textiles" />);
    expect(screen.queryByRole("button", { name: /^Textiles$/ })).toBeNull();
    expect(document.querySelector('[data-part="type-known"]')).toHaveTextContent("Kind of business: Textiles");
    name("Asha Silks");
    submit();
    await waitFor(() => expect(action).toHaveBeenCalledWith({ businessType: "textiles", language: "en", businessName: "Asha Silks" }));
  });
  it("'Change' brings the list back, with the known kind ticked, and a new choice is what is sent", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={{ ...words, known: "Kind of business: {name}", change: "Change" }} lang="en" action={action} groups={groups} remembered="textiles" />);
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(document.querySelector('[data-part="type-known"]')).toBeNull();
    expect(chip("Textiles")).toHaveAttribute("aria-pressed", "true");
    pick("Gym");
    name("Iron Gym");
    submit();
    await waitFor(() => expect(action).toHaveBeenCalledWith({ businessType: "gym", language: "en", businessName: "Iron Gym" }));
  });
  it("a kind the list does not offer is asked again (nothing is skipped on a guess)", () => {
    render(<SetupForm words={{ ...words, known: "Kind of business: {name}", change: "Change" }} lang="en" action={vi.fn()} groups={groups} remembered="no_such_kind" />);
    expect(document.querySelector('[data-part="type-known"]')).toBeNull();
    expect(chip("Gym")).toBeInTheDocument();
  });
  it("(old: the list with the kind ticked, when the words for skipping are not given)", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="en" action={action} groups={groups} remembered="textiles" />);
    name("Asha Silks");
    submit();
    await waitFor(() => expect(action).toHaveBeenCalledWith({ businessType: "textiles", language: "en", businessName: "Asha Silks" }));
  });
  it("'Other' asks what the business is (2 to 60 letters) and sends it with the choice", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="en" action={action} groups={groups} otherId="other" />);
    expect(screen.queryByLabelText("What is your business?")).toBeNull();
    pick("Other");
    const label = screen.getByLabelText("What is your business?");
    expect(label).toBeRequired();
    expect(label).toHaveAttribute("minlength", "2");
    expect(label).toHaveAttribute("maxlength", "60");
    fireEvent.change(label, { target: { value: "Paver block dealer" } });
    name("Rao Pavers");
    submit();
    await waitFor(() => expect(action).toHaveBeenCalledWith({ businessType: "other", language: "en", businessName: "Rao Pavers", businessLabel: "Paver block dealer" }));
  });
  it("makes the chosen language the one the app speaks", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="en" action={action} groups={groups} remembered="textiles" />);
    fireEvent.click(screen.getByRole("radio", { name: "हिन्दी" }));
    name("Asha Silks");
    submit();
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app"));
    expect(document.cookie).toContain("sme_lang=hi");
    expect(action).toHaveBeenCalledWith({ businessType: "textiles", language: "hi", businessName: "Asha Silks" });
  });
  it("no kind chosen says so and sends nothing", () => {
    const action = vi.fn();
    render(<SetupForm words={words} lang="en" action={action} groups={groups} />);
    name("Asha Silks");
    submit();
    expect(screen.getByRole("alert")).toHaveTextContent("No match.");
    expect(action).not.toHaveBeenCalled();
  });
  it("one screen (owner, 14 Dec 2026): a few words pick the type at once, with no list on the screen until asked", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="en" action={action} groups={groups} otherId="other" />);
    expect(document.querySelector('[data-part="type-list"]')).toBeNull();
    expect(screen.getByText("A few words, in any language.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("What does your business do?"), { target: { value: "gym and training" } });
    expect(document.querySelector('[data-part="type-picked"]')).toHaveTextContent("We picked: Gym");
    expect(chip("Gym")).toHaveAttribute("aria-pressed", "true");
    name("Iron Gym");
    submit();
    await waitFor(() => expect(action).toHaveBeenCalledWith({ businessType: "gym", language: "en", businessName: "Iron Gym" }));
  });
  it("words that match nothing say so and pick nothing; 'Other' then takes the words typed as what the business is", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="en" action={action} groups={groups} otherId="other" />);
    fireEvent.change(screen.getByLabelText("What does your business do?"), { target: { value: "paver block dealer" } });
    expect(document.querySelector('[data-part="type-none"]')).toHaveTextContent("No match.");
    expect(document.querySelector('[data-part="type-picked"]')).toBeNull();
    pick("Other");
    expect(screen.getByLabelText("What is your business?")).toHaveValue("paver block dealer");
    name("Rao Pavers");
    submit();
    await waitFor(() => expect(action).toHaveBeenCalledWith({ businessType: "other", language: "en", businessName: "Rao Pavers", businessLabel: "paver block dealer" }));
  });
  it("'More types' opens the full list on demand, and a choice there closes it", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: true }));
    render(<SetupForm words={words} lang="en" action={action} groups={groups} otherId="other" />);
    fireEvent.click(screen.getByRole("button", { name: "More types" }));
    expect(document.querySelector('[data-part="type-list"]')).not.toBeNull();
    const tile = await screen.findByRole("radio", { name: /Textiles/ });
    fireEvent.click(tile);
    await waitFor(() => expect(document.querySelector('[data-part="type-list"]')).toBeNull());
    expect(chip("Textiles")).toHaveAttribute("aria-pressed", "true");
  });
  it("the language is four small pills, the one in use ticked", () => {
    render(<SetupForm words={words} lang="kn" action={vi.fn()} groups={groups} />);
    const radios = screen.getAllByRole("radio").filter((r) => r.getAttribute("name") === "language");
    expect(radios).toHaveLength(4);
    expect(screen.getByRole("radio", { name: "ಕನ್ನಡ" })).toBeChecked();
    expect(document.querySelector('[data-part="setup-continue"]')?.className).toContain("sticky");
  });
  it("a refusal the API explains is shown as it sent it (English); any other failure, the generic sentence; the screen stays", async () => {
    const action = vi.fn(async (): Promise<CompleteSetupResult> => ({ ok: false, error: "Your plan includes one workspace and you already have it." }));
    render(<SetupForm words={words} lang="te" action={action} groups={groups} remembered="textiles" />);
    name("Asha Silks");
    submit();
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Your plan includes one workspace and you already have it.");
    expect(alert).toHaveAttribute("lang", "en");
    action.mockRejectedValue(new Error("network"));
    submit();
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong."));
    expect(screen.getByRole("alert")).not.toHaveAttribute("lang");
    expect(push).not.toHaveBeenCalled();
  });
});

describe("/setup", () => {
  it("needs a session, and draws the questions in the visitor's language: the kind (one list), the name, the language", async () => {
    render(await SetupPage());
    expect(requireUser).toHaveBeenCalled();
    expect(screen.getByRole("heading", { level: 1, name: "Set up your business" })).toBeInTheDocument();
    expect(screen.getByRole("searchbox")).toBeInTheDocument();
    expect(screen.getByLabelText("Your business name")).toBeRequired();
    expect(screen.getAllByRole("radio", { checked: false }).filter((r) => r.getAttribute("name") === "language").length + screen.getAllByRole("radio").filter((r) => r.getAttribute("name") === "language" && (r as HTMLInputElement).checked).length).toBe(4); // the four languages (the kinds are tiles)
    expect(fetchAccountSetup).toHaveBeenCalledWith("t");
    // one screen: a handful of quick picks (the first type of each group, and Other), never the whole list
    const cards = document.querySelectorAll("[data-pack-card]").length;
    expect(cards).toBeGreaterThan(1);
    expect(cards).toBeLessThanOrEqual(9);
    expect(cards).toBeLessThan(IDS.length);
    expect(screen.getByLabelText("What does your business do?")).toBeInTheDocument();
  });
  it("is wired to the real completeSetup action, with the kind the account carries", async () => {
    requireUser.mockResolvedValue({ id: "u", accessToken: "t", signupPack: IDS[1] });
    completeSetup.mockResolvedValue({ ok: true });
    render(await SetupPage());
    name("Asha Silks");
    submit();
    await waitFor(() => expect(completeSetup).toHaveBeenCalledWith({ businessType: IDS[1], language: "en", businessName: "Asha Silks" }));
  });
  it("an unknown or malformed kind from the account is not trusted: nothing is chosen", async () => {
    for (const signupPack of ["a_type_nobody_offers", "Not A Code"]) {
      requireUser.mockResolvedValue({ id: "u", accessToken: "t", signupPack });
      render(await SetupPage());
      expect(document.querySelectorAll('[data-pack-card][aria-checked="true"]')).toHaveLength(0);
      cleanup();
    }
  });
  it("sends a person it has nothing to do for on to /app: the business exists, or an invited person", async () => {
    fetchAccountSetup.mockResolvedValue({ state: "done", tenantId: "22222222-2222-2222-2222-222222222222", businessName: null });
    await expect(SetupPage()).rejects.toThrow(/app/);
    fetchAccountSetup.mockResolvedValue({ state: "none", tenantId: null, businessName: null });
    await expect(SetupPage()).rejects.toThrow(/app/);
  });
  it("sends a rejected session to sign in, and still shows the form when the state cannot be read (the action decides)", async () => {
    fetchAccountSetup.mockRejectedValue(new ApiAuthError("x"));
    await expect(SetupPage()).rejects.toThrow(/login/);
    fetchAccountSetup.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "x"));
    render(await SetupPage());
    expect(screen.getByRole("button", { name: "Continue" })).toBeEnabled();
  });
  it("a visitor with no session is sent to sign in", async () => {
    requireUser.mockImplementation(() => redirectMock("/login"));
    await expect(SetupPage()).rejects.toThrow();
  });
  it("when the server cannot list the kinds, the kind the account carries still goes (the database decides) and the name is asked", async () => {
    packList.mockRejectedValue(new Error("down"));
    requireUser.mockResolvedValue({ id: "u", accessToken: "t", signupPack: IDS[1] });
    completeSetup.mockResolvedValue({ ok: true });
    render(await SetupPage());
    expect(screen.queryByRole("searchbox")).toBeNull();
    name("Asha Silks");
    submit();
    await waitFor(() => expect(completeSetup).toHaveBeenCalledWith({ businessType: IDS[1], language: "en", businessName: "Asha Silks" }));
  });
});

describe("/setup and the opening sign-up checks (review C3, 1 Dec 2026)", () => {
  const STATUS = { open: true, termsVersion: "2026-11-30", privacyVersion: "2026-11-30", aupVersion: "2026-11-30", emailConfirmed: true, emailBlocked: false, consentDone: false, phoneVerified: false, trialClaimed: false };
  it("a status that cannot be read shows no business form: it says so and offers to try again", async () => {
    signupState.mockResolvedValue({ kind: "unreadable" });
    render(await SetupPage());
    expect(screen.getByRole("alert")).toHaveTextContent("We could not do that just now.");
    expect(screen.getByRole("link", { name: "Try again" })).toHaveAttribute("href", "/setup");
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
    expect(screen.queryByLabelText("Your business name")).toBeNull();
  });
  it("says 'Two questions' only when it asks two: with a kind known from sign-up it says one and does not list the kinds", async () => {
    requireUser.mockResolvedValue({ id: "u", accessToken: "t", signupPack: IDS[0] });
    render(await SetupPage());
    expect(screen.getByText("One question, then your Today screen.")).toBeInTheDocument();
    expect(screen.queryByText("Two questions, then your Today screen.")).toBeNull();
    expect(document.querySelector('[data-part="type-known"]')).not.toBeNull();
    cleanup();
    requireUser.mockResolvedValue({ id: "u", accessToken: "t" });
    render(await SetupPage());
    expect(screen.getByText("Two questions, then your Today screen.")).toBeInTheDocument();
    expect(document.querySelector('[data-part="type-known"]')).toBeNull();
  });
  it("open and not agreed: the consent step, not the form", async () => {
    signupState.mockResolvedValue({ kind: "status", status: STATUS });
    render(await SetupPage());
    expect(document.querySelector('[data-part="signup-consent"]')).not.toBeNull();
    expect(screen.queryByLabelText("Your business name")).toBeNull();
  });
  // C1's #1528 (owner, 16 Dec 2026: sign-up opens WITHOUT the phone step; the e-mail-only free start is ₹30)
  const AGREED = { ...STATUS, consentDone: true, phoneRequired: false, freeStartPaise: 3000 };
  it("phone_required false: never the phone screen (“One quick check”), straight to the business form", async () => {
    signupState.mockResolvedValue({ kind: "status", status: AGREED });
    render(await SetupPage());
    expect(document.querySelector('[data-part="signup-phone"]')).toBeNull();
    expect(screen.queryByText("One quick check")).toBeNull();
    expect(screen.getByLabelText("Your business name")).toBeInTheDocument();
    cleanup();
    // with the phone required and not verified, the phone screen comes first (as before)
    signupState.mockResolvedValue({ kind: "status", status: { ...AGREED, phoneRequired: true, freeStartPaise: null } });
    render(await SetupPage());
    expect(document.querySelector('[data-part="signup-phone"]')).not.toBeNull();
    expect(screen.queryByLabelText("Your business name")).toBeNull();
  });
  it("says the free start THIS person gets, from the status (₹30), never the pricing catalogue's; nothing when it is unknown or already claimed", async () => {
    signupState.mockResolvedValue({ kind: "status", status: AGREED });
    render(await SetupPage());
    expect(document.querySelector('[data-part="setup-free-start"]')).toHaveTextContent("Your free start: ₹30 of credit, added when your business is made.");
    expect(document.body.textContent).not.toMatch(/₹100|₹50/);
    for (const status of [{ ...AGREED, freeStartPaise: null }, { ...AGREED, trialClaimed: true }, { ...AGREED, open: false }]) {
      cleanup();
      signupState.mockResolvedValue({ kind: "status", status });
      render(await SetupPage());
      expect(document.querySelector('[data-part="setup-free-start"]')).toBeNull();
    }
  });
  it("the business is made but the free start was not given: the one plain sentence, then Continue goes to the app", async () => {
    completeSetup.mockResolvedValue({ ok: true, notice: "Today's free starts are used up. Try again tomorrow, or add credits." } satisfies CompleteSetupResult);
    render(<SetupForm action={completeSetup} lang="en" groups={groups} remembered="textiles" otherId="other" words={{ ...words, made: "Your business is ready." }} />);
    name("Asha Silks");
    submit();
    await waitFor(() => expect(document.querySelector('[data-part="setup-free-start-refused"]')).toHaveTextContent("Today's free starts are used up. Try again tomorrow, or add credits."));
    expect(screen.getByText("Your business is ready.")).toBeInTheDocument();
    expect(push).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(push).toHaveBeenCalledWith("/app");
  });
  it("when the action answers that a check comes first, the form reads the page again", async () => {
    completeSetup.mockResolvedValue({ ok: false, error: "", reload: true } satisfies CompleteSetupResult);
    render(<SetupForm action={completeSetup} lang="en" groups={groups} remembered="textiles" otherId="other" words={words} />);
    name("Asha Silks");
    submit();
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(push).not.toHaveBeenCalled();
  });
});
