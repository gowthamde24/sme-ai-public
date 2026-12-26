import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { SettingsV6Data } from "@/app/app/tenants/[tenantId]/settings/settings-v6-data";
import { appDict } from "@/i18n/app";

import { SettingsV6, type SettingsV6Props } from "./SettingsV6";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: () => undefined, replace: () => undefined }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
afterEach(() => {
  cleanup();
  refresh.mockClear();
});

const DATA: SettingsV6Data = {
  business: { name: "Lakshmi Sarees", city: "Hyderabad", phone: null, addressLine: "12-4-56, Gandhi Road", area: "Dharmavaram", pincode: "515671", mapsUrl: null, languages: ["te", "en"], logoUrl: null },
  gstin: "36AABCU9603R1ZX",
  team: [
    { name: "Lakshmi", role: "owner", you: true },
    { name: "Ravi", role: "admin", you: false },
    { name: null, role: "sales", you: false },
  ],
  whatsapp: { state: "connected", phone: "+91 90000 00000" },
  templates: { approved: 6, review: 4 },
  sources: { active: 2, total: 2 },
  phone: { state: "none", number: null },
  hours: { weekly_hours: { mon: { open: "10:00", close: "20:30" }, tue: { open: "10:00", close: "20:30" }, wed: { open: "10:00", close: "20:30" }, thu: { open: "10:00", close: "20:30" }, fri: { open: "10:00", close: "24:00" }, sat: { open: "09:00", close: "13:00" }, sun: null }, closed_dates: ["2026-12-25", "2026-12-31"], slot_minutes: 30, max_parallel: 2, is_default: false },
  developer: null,
};
const props = (over: Partial<SettingsV6Props> = {}): SettingsV6Props => ({
  words: appDict("en") as Record<string, string>,
  lang: "en",
  base: "/app/tenants/t1",
  title: "Settings",
  help: <button type="button">?</button>,
  admin: true,
  data: DATA,
  tenantName: "Lakshmi Sarees",
  theme: "system",
  langLabel: "Language",
  notificationsHref: "/app/tenants/t1/settings?section=notifications",
  save: async () => ({ ok: true }),
  ...over,
});
const card = (part: string) => document.querySelector(`[data-part="${part}"]`) as HTMLElement;

describe("Settings (design system v6)", () => {
  it("every list is a valid definition list: each row holds only its label (dt) and values (dd), so a screen reader pairs them (axe dlitem, 16 Dec 2026)", () => {
    const { container } = render(<SettingsV6 {...props()} />);
    const lists = [...container.querySelectorAll("dl")];
    expect(lists.length).toBeGreaterThan(0);
    for (const dl of lists) {
      for (const row of [...dl.children]) {
        expect(["DIV", "DT", "DD"]).toContain(row.tagName);
        if (row.tagName === "DIV") expect([...row.children].every((c) => c.tagName === "DT" || c.tagName === "DD"), row.outerHTML.slice(0, 160)).toBe(true);
      }
    }
  });
  it("shows the seven cards in the owner's order, under the page header with the '?'", () => {
    render(<SettingsV6 {...props()} />);
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "?" })).toBeInTheDocument();
    const order = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent);
    expect(order).toEqual(["Business", "Team", "Quotes", "Connections", "Notifications", "Language and theme", "Privacy and data", "Privacy and legal", "Developer API keys"]);
    expect(screen.getByRole("link", { name: "Delete your data" })).toHaveAttribute("href", "/data-deletion"); // two clicks from anywhere: Settings, then this
  });

  it("Business shows the real values, says 'Not set yet' for what has no reader, and sends each Edit to the screen that already does it", () => {
    render(<SettingsV6 {...props()} />);
    const biz = card("settings-business");
    expect(within(biz).getByText("Lakshmi Sarees")).toBeInTheDocument();
    expect(within(biz).getByText("Hyderabad")).toBeInTheDocument();
    expect(within(biz).getByText("36AABCU9603R1ZX")).toBeInTheDocument();
    expect(within(biz).getByRole("link", { name: "Edit Opening hours" })).toHaveAttribute("href", "/app/tenants/t1/visits?view=hours");
    expect(within(biz).getByRole("link", { name: "Edit GST number" })).toHaveAttribute("href", "/app/tenants/t1/settings?section=business");
    const logo = within(biz).getByText("Logo").closest('[data-part="settings-row"]') as HTMLElement;
    expect(within(logo).getByText("Not set yet")).toBeInTheDocument();
  });

  it("the Business card shows the full street address; the Owner edits it in place with the same Publish, an Admin reads it only", async () => {
    const save = vi.fn(async (_p: unknown, _f: FormData) => ({ ok: true }) as const);
    const { unmount } = render(<SettingsV6 {...props({ save, owner: true })} />);
    const addr = card("settings-business").querySelector('[data-part="business-address"]') as HTMLElement;
    expect(addr).toHaveTextContent("12-4-56, Gandhi Road");
    expect(addr).toHaveTextContent("Dharmavaram, 515671");
    fireEvent.click(screen.getByRole("button", { name: "Edit Business" }));
    fireEvent.change(screen.getByLabelText("PIN code"), { target: { value: "515672" } });
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const fd = save.mock.calls[0][1];
    expect(fd.get("address_line")).toBe("12-4-56, Gandhi Road");
    expect(fd.get("area")).toBe("Dharmavaram");
    expect(fd.get("pincode")).toBe("515672");
    unmount();
    render(<SettingsV6 {...props({ save })} />);
    expect(screen.getByText("12-4-56, Gandhi Road")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Edit Business" }));
    expect(screen.queryByLabelText("PIN code")).toBeNull();
    expect(screen.queryByLabelText("Street address")).toBeNull();
  });

  it("a shop with no address yet says 'Not set yet' on the address line", () => {
    render(<SettingsV6 {...props({ data: { ...DATA, business: { ...DATA.business!, addressLine: null, area: null, pincode: null } } })} />);
    expect(card("settings-business").querySelector('[data-part="business-address"]')).toHaveTextContent("Not set yet");
  });

  it("Opening hours shows the real week, Monday to Sunday, a closed day greyed, what the hours decide and the extra closed dates", () => {
    render(<SettingsV6 {...props()} />);
    const week = card("settings-business").querySelector('[data-part="week"]') as HTMLElement;
    expect([...week.querySelectorAll("[data-day]")].map((d) => d.getAttribute("data-day"))).toEqual(["mon", "tue", "wed", "thu", "fri", "sat", "sun"]);
    expect(week.querySelector('[data-day="fri"]')).toHaveTextContent("Fri10 am–12 am");
    const sun = week.querySelector('[data-day="sun"]') as HTMLElement;
    expect(sun).toHaveAttribute("data-closed", "true");
    expect(sun).toHaveTextContent("SunClosed");
    expect(card("settings-business")).toHaveTextContent("These hours decide when customers can book a visit.");
    expect(card("settings-business")).toHaveTextContent("Closed on 2 extra dates");
    expect(card("settings-business")).not.toHaveTextContent("standard hours");
  });

  it("says the hours are the standard ones until the business saves its own, and 'Not set yet' when they could not be read; a non-admin sees no timings row", () => {
    const { rerender } = render(<SettingsV6 {...props({ data: { ...DATA, hours: { ...DATA.hours!, is_default: true } } })} />);
    expect(card("settings-business")).toHaveTextContent("These are the standard hours. You have not saved your own yet.");
    rerender(<SettingsV6 {...props({ data: { ...DATA, hours: null } })} />);
    const row = card("settings-business").querySelector('[data-row="hours"]') as HTMLElement;
    expect(within(row).getByText("Not set yet")).toBeInTheDocument();
    expect(within(row).getByRole("link", { name: "Edit Opening hours" })).toBeInTheDocument();
    rerender(<SettingsV6 {...props({ admin: false })} />);
    expect(card("settings-business").querySelector('[data-row="hours"]')).toBeNull();
  });

  it("Business Edit opens name and city in place with ONE Publish that sends the languages unchanged; success closes the form with a line", async () => {
    const save = vi.fn(async (_p: unknown, _f: FormData) => ({ ok: true }) as const);
    render(<SettingsV6 {...props({ save })} />);
    fireEvent.click(screen.getByRole("button", { name: "Edit Business" }));
    fireEvent.change(screen.getByLabelText("Business name"), { target: { value: "Lakshmi Silks" } });
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    const fd = save.mock.calls[0][1];
    expect(fd.get("name")).toBe("Lakshmi Silks");
    expect(fd.get("town")).toBe("Hyderabad");
    expect(fd.getAll("languages")).toEqual(["te", "en"]);
    expect(await screen.findByRole("status")).toHaveTextContent("Published. Your new details show everywhere now.");
    expect(screen.queryByLabelText("Business name")).toBeNull();
  });

  it("a refusal shows Settings > Business's own sentence and keeps the form open; Cancel closes it", async () => {
    render(<SettingsV6 {...props({ save: async () => ({ ok: false, error: "role" }) })} />);
    fireEvent.click(screen.getByRole("button", { name: "Edit Business" }));
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the Owner or an Admin can change this.");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("a member who does not run the business cannot edit the Business card and does not see the connections or the developer card", () => {
    render(<SettingsV6 {...props({ admin: false })} />);
    expect(screen.queryByRole("button", { name: "Edit Business" })).toBeNull();
    expect(within(card("settings-connections")).getByText("Only the owner and admins see the connections.")).toBeInTheDocument();
    expect(card("settings-developer")).toBeNull();
    expect(screen.queryByRole("link", { name: /Edit GST/ })).toBeNull();
  });

  it("Team lists the people with their role words, an unnamed one gets a plain word, and the owner and admins are named as the quote rule-setters", () => {
    render(<SettingsV6 {...props()} />);
    const team = card("settings-team");
    expect(within(team).getByText("3 people")).toBeInTheDocument();
    expect(within(team).getByText("a team member")).toBeInTheDocument();
    expect(within(team).getByText("Owners and Admins, with a second factor")).toBeInTheDocument();
    expect(within(team).getByRole("link", { name: "Edit Who can approve quotes" })).toHaveAttribute("href", "/app/tenants/t1/settings?section=quotes");
    expect(within(team).getByRole("link", { name: "Edit Team" })).toHaveAttribute("href", "/app/tenants/t1/team");
  });

  it("Connections shows the WhatsApp number with its state, the live sources and the business number in the status colours; a business number not set says so", () => {
    render(<SettingsV6 {...props()} />);
    const con = card("settings-connections");
    expect(within(con).getByText("+91 90000 00000")).toBeInTheDocument();
    expect(con.querySelector('[data-status="completed"]')).toHaveTextContent("Connected");
    expect(within(con).getByText("2 connected")).toBeInTheDocument();
    expect(con.querySelector('[data-status="no_answer"]')).toHaveTextContent("Not set up yet");
    expect(within(con).getByRole("link", { name: "Edit WhatsApp number" })).toHaveAttribute("href", "/app/tenants/t1/integrations/whatsapp");
    expect(within(con).getByRole("link", { name: "Edit Connectors" })).toHaveAttribute("href", "/app/tenants/t1/lead-sources");
    expect(within(con).getByRole("link", { name: "Edit Business number for calls" })).toHaveAttribute("href", "/app/tenants/t1/phone-number");
    expect(within(con).getByRole("link", { name: "Edit Calls put through to you" })).toHaveAttribute("href", "/app/tenants/t1/ai-team/training?section=rules");
  });

  it("a part that could not be read says 'Not set yet' instead of a made-up value", () => {
    render(<SettingsV6 {...props({ data: { business: null, gstin: undefined, team: null, whatsapp: null, templates: null, sources: null, phone: null, hours: null, developer: null } })} />);
    expect(within(card("settings-business")).getByText("Lakshmi Sarees")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit Business" })).toBeNull();
    expect(within(card("settings-team")).getAllByText("Not set yet").length).toBeGreaterThan(0);
    expect(within(card("settings-business")).getAllByText("Not set yet").length).toBeGreaterThan(1);
    expect(within(card("settings-connections")).getAllByText("Not set yet").length).toBe(6);
  });

  it("Connections has one line for the message templates: how many are approved and under review, and Open goes to Chats, Templates (owner, 16 Nov)", () => {
    render(<SettingsV6 {...props()} />);
    const row = within(card("settings-connections")).getByText("Message templates").closest('[data-part="settings-row"]') as HTMLElement;
    expect(row).toHaveTextContent("6 approved · 4 under review");
    expect(within(row).getByRole("link", { name: "Open Message templates" })).toHaveAttribute("href", expect.stringMatching(/\/chats\/templates$/));
  });

  it("Notifications links to its screen where that is on, Language and theme has the real switches and names the languages the assistant speaks", () => {
    const { rerender } = render(<SettingsV6 {...props()} />);
    expect(within(card("settings-notifications")).getByRole("link", { name: "Edit Notifications" })).toHaveAttribute("href", "/app/tenants/t1/settings?section=notifications");
    rerender(<SettingsV6 {...props({ notificationsHref: null })} />);
    expect(within(card("settings-notifications")).queryByRole("link")).toBeNull();
    const lang = card("settings-language");
    expect(within(lang).getByRole("combobox", { name: "Language" })).toBeInTheDocument();
    expect(within(lang).getByRole("button", { name: "Dark" })).toBeInTheDocument();
    expect(lang).toHaveTextContent("Your assistant speaks: తెలుగు, English");
  });

  it("Privacy and data only links to the existing Privacy screen: no delete or export button here, and (owner, 30 Nov 2026) no draft mark and no claim of a legal review", () => {
    render(<SettingsV6 {...props()} />);
    const priv = card("settings-privacy");
    expect(priv.textContent).not.toMatch(/draft|reviewed|legal/i);
    expect(within(priv).getByRole("link", { name: "Open Privacy" })).toHaveAttribute("href", "/app/tenants/t1/settings?section=privacy");
    expect(within(priv).queryAllByRole("button")).toHaveLength(0);
    for (const k of ["export", "delete", "consent"]) expect(priv.querySelector(`[data-part="privacy-${k}"]`)).not.toBeNull();
  });

  it("Developer API keys are test mode only: no key is shown and the create button is disabled", () => {
    render(<SettingsV6 {...props()} />);
    const dev = card("settings-developer");
    expect(dev).toHaveTextContent("Test mode only");
    expect(within(dev).getByText("No keys yet")).toBeInTheDocument();
    expect(within(dev).getByRole("button", { name: "Create a test key (coming soon)" })).toBeDisabled();
    expect(dev.textContent).not.toMatch(/sk_|pk_/);
  });

  it("with the test keys on, the Developer card is the real one (its keys, no 'coming soon'); a person who is not an Owner or Admin gets no card", async () => {
    const key = { id: "22222222-2222-4222-8222-222222222222", name: "Website form", mode: "test" as const, prefix: "sk_test_ab12", last4: "wxyz", scopes: ["leads:write" as const], createdAt: "2026-11-12T05:00:00Z", lastUsedAt: null, rotatedAt: null, revokedAt: null, ipAllow: [] };
    const actions = { create: vi.fn(), rotate: vi.fn(), revoke: vi.fn() };
    const { rerender } = render(<SettingsV6 {...props({ data: { ...DATA, developer: { keys: [key], usage: null, mock: false, live: false } }, developerActions: actions })} />);
    expect(await screen.findByText("Website form")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create a test key (coming soon)" })).toBeNull();
    rerender(<SettingsV6 {...props({ admin: false, data: { ...DATA, developer: { keys: [key], usage: null, mock: false, live: false } }, developerActions: actions })} />);
    expect(card("settings-developer")).toBeNull();
  });

  it("says nothing about a provider, a cost or an assistant's name", () => {
    render(<SettingsV6 {...props()} />);
    expect(document.body.textContent).not.toMatch(/Sarvam|Exotel|Plivo|Twilio|Razorpay|Gemini|OpenAI|Anthropic|Claude|AI team/i);
  });
});
