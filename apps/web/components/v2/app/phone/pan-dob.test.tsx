import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));

import { appDict } from "@/i18n/app";
import type { AccountType, KycStatus } from "@/lib/api/business-kyc";
import { panDobIso, panDobIsoProblem, panDobProblem } from "@/lib/phone-kyc/rules";
import type { OwnNumber } from "@/lib/phone-picker/types";

import { VerifyBusiness, type VerifyActions } from "./VerifyBusiness";

/** VoiceLink's PAN step needs the date on the card (25 Dec 2026): date of birth for a person, of incorporation for a business; sent as pan_dob "YYYY-MM-DD". */
const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("pick.")));
const STATUS = (account: AccountType): KycStatus => ({ state: "in_progress", accountType: account, step: "pan", steps: { pan: false, aadhaar: false }, missing: [], reason: null });
const OWN: OwnNumber = { number: "+919429492465", display: "+91 94294 92465", type: "mobile", state: "calls_off", label: null };
const actionsFor = (over: Partial<VerifyActions> = {}): VerifyActions => ({
  status: vi.fn(async () => null),
  start: vi.fn(async () => ({ ok: true as const, data: STATUS("individual") })),
  details: vi.fn(async () => ({ ok: true as const, data: STATUS("individual") })),
  pan: vi.fn(async () => ({ ok: true as const, data: STATUS("individual") })),
  gst: vi.fn(async () => ({ ok: true as const, data: STATUS("individual") })),
  aadhaar: vi.fn(async () => ({ ok: true as const, data: { url: "https://digilocker.example/x" } })),
  submit: vi.fn(async () => ({ ok: true as const, data: STATUS("individual") })),
  uploadUrl: "/up",
  ...over,
});
const file = () => new File([new Uint8Array([1, 2, 3])], "pan.png", { type: "image/png" });
const fill = (day: string, month: string, year: string) => {
  fireEvent.change(screen.getByLabelText("PAN number"), { target: { value: "ABCDE1234F" } });
  fireEvent.change(screen.getByLabelText("Name on the PAN card"), { target: { value: "Asha Rao" } });
  fireEvent.change(screen.getByLabelText("Day"), { target: { value: day } });
  fireEvent.change(screen.getByLabelText("Month"), { target: { value: month } });
  fireEvent.change(screen.getByLabelText("Year"), { target: { value: year } });
  fireEvent.blur(screen.getByLabelText("Year"));
  fireEvent.change(screen.getByLabelText("PAN card photo or PDF"), { target: { files: [file()] } });
};
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the date rule", () => {
  const now = new Date(2026, 11, 25, 12);
  it("a real date from 1900 to yesterday; today, the future, impossible dates and empty boxes are refused", () => {
    expect(panDobIso("5", "8", "1975")).toBe("1975-08-05");
    expect(panDobProblem("15", "08", "1975", now)).toBeNull();
    expect(panDobProblem("24", "12", "2026", now)).toBeNull();
    expect(panDobProblem("25", "12", "2026", now)).toBe("dob_today");
    expect(panDobProblem("26", "12", "2026", now)).toBe("dob");
    expect(panDobProblem("31", "02", "1990", now)).toBe("dob");
    expect(panDobProblem("01", "01", "1899", now)).toBe("dob");
    expect(panDobProblem("", "", "", now)).toBe("required");
    expect(panDobProblem("15", "08", "75", now)).toBe("dob");
    expect(panDobIsoProblem("1975-08-15", now)).toBeNull();
    expect(panDobIsoProblem("15/08/1975", now)).toBe("dob");
  });
});

describe("the PAN step asks the date on the card", () => {
  it("a person: date of birth, in the order number, name, date, photo; sent as YYYY-MM-DD", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, data: STATUS("individual") }) })));
    const a = actionsFor();
    render(<VerifyBusiness words={WORDS} status={STATUS("individual")} own={OWN} canEdit actions={a} buyHref="/b" />);
    expect(document.querySelector('[data-part="pan-dob"] legend')).toHaveTextContent("Date of birth (as on the PAN card)");
    expect(screen.getByText("Printed on the card under the name. Day, month, year.")).toBeInTheDocument();
    const order = [...document.querySelectorAll('[data-part="doc-pan"] input')].map((e) => e.id || e.getAttribute("aria-label"));
    expect(order).toEqual(["kyc-num-pan", "kyc-holder", "kyc-dob-day", "kyc-dob-month", "kyc-dob-year", "kyc-file-pan"]);
    fill("5", "8", "1975");
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(a.pan).toHaveBeenCalledWith("ABCDE1234F", "Asha Rao", "1975-08-05"));
  });
  it("a business: date of incorporation", () => {
    render(<VerifyBusiness words={WORDS} status={STATUS("business")} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    expect(document.querySelector('[data-part="pan-dob"] legend')).toHaveTextContent("Date of incorporation (as on the PAN card)");
  });
  it("today's date (a phone's own fill) is refused with a sentence; Send stays off", () => {
    const now = new Date();
    render(<VerifyBusiness words={WORDS} status={STATUS("individual")} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    fill(String(now.getDate()), String(now.getMonth() + 1), String(now.getFullYear()));
    expect(screen.getByText("Today's date cannot be right here. Type the date printed on the card.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });
  it("the API's new refusals have their sentences: the date does not match, the PAN not accepted, the date field refused", async () => {
    vi.stubGlobal("fetch", vi.fn());
    for (const [r, words] of [
      [{ ok: false as const, error: "refused" as const, reason: "pan_dob_mismatch" as const }, "The date does not match the PAN records. Type it exactly as on the card."],
      [{ ok: false as const, error: "refused" as const, reason: "pan_not_accepted" as const }, "The phone service did not accept this PAN. The number may still be right."],
      [{ ok: false as const, error: "invalid" as const, fieldReasons: { pan_dob: "dob_invalid" } }, "Type the date as on the card: day, month and year"],
    ] as const) {
      render(<VerifyBusiness words={WORDS} status={STATUS("individual")} own={OWN} canEdit actions={actionsFor({ pan: vi.fn(async () => r) })} buyHref="/b" />);
      fill("15", "08", "1975");
      fireEvent.click(screen.getByRole("button", { name: "Send" }));
      expect(await screen.findByRole("alert")).toHaveTextContent(words);
      cleanup();
    }
  });
});

describe("the phone service's answer on the PAN (pan_check)", () => {
  const withCheck = (panCheck: KycStatus["panCheck"], steps: KycStatus["steps"] = { pan: true, aadhaar: false }): KycStatus => ({ ...STATUS("individual"), step: "aadhaar", steps, panCheck });
  it("a date or name mismatch opens the PAN step again even with its paper in, with the sentence", () => {
    render(<VerifyBusiness words={WORDS} status={withCheck("date_mismatch")} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    expect(document.querySelector('[data-part="pan-check"]')).toHaveTextContent("The date does not match the PAN records. Type it exactly as on the card.");
    expect(document.querySelector('[data-doc="pan"] [data-part="doc-pan"]')).not.toBeNull();
    cleanup();
    render(<VerifyBusiness words={WORDS} status={withCheck("name_mismatch", { pan: true, aadhaar: true })} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    expect(document.querySelector('[data-part="pan-check"]')).toHaveTextContent("The name does not match the PAN card.");
    expect(document.querySelector('[data-doc="pan"] [data-part="doc-pan"]')).not.toBeNull();
  });
  it("checking: said as being checked, and the next step stays open", () => {
    render(<VerifyBusiness words={WORDS} status={withCheck("checking")} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    expect(document.querySelector('[data-part="pan-check"]')).toHaveTextContent("Your PAN is being checked. You can go on with the next steps.");
    expect(document.querySelector('[data-doc="aadhaar"] [data-part="doc-aadhaar"]')).not.toBeNull();
  });
  it("submit while the PAN is still checked: pan_still_checking has its sentence", async () => {
    const a = actionsFor({ submit: vi.fn(async () => ({ ok: false as const, error: "refused" as const, reason: "pan_still_checking" as const })) });
    render(<VerifyBusiness words={WORDS} status={withCheck("checking", { pan: true, aadhaar: true })} own={OWN} canEdit actions={a} buyHref="/b" />);
    fireEvent.click(document.querySelector('[data-part="submit"]') as HTMLElement);
    expect(await screen.findByRole("alert")).toHaveTextContent("Your PAN is still being checked. Please try again later.");
  });
});

describe("pan_not_accepted on a person's account with a business PAN also gets the business hint", () => {
  it("the hint points to Change", async () => {
    vi.stubGlobal("fetch", vi.fn());
    const a = actionsFor({ pan: vi.fn(async () => ({ ok: false as const, error: "refused" as const, reason: "pan_not_accepted" as const })) });
    render(<VerifyBusiness words={WORDS} status={STATUS("individual")} own={OWN} canEdit actions={a} buyHref="/b" />);
    fireEvent.change(screen.getByLabelText("PAN number"), { target: { value: "AAFCR1234K" } });
    fireEvent.change(screen.getByLabelText("Name on the PAN card"), { target: { value: "Asha Rao" } });
    fireEvent.change(screen.getByLabelText("Day"), { target: { value: "15" } });
    fireEvent.change(screen.getByLabelText("Month"), { target: { value: "08" } });
    fireEvent.change(screen.getByLabelText("Year"), { target: { value: "1975" } });
    fireEvent.change(screen.getByLabelText("PAN card photo or PDF"), { target: { files: [file()] } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(document.querySelector('[data-part="pan-business"]')).not.toBeNull());
    expect(document.querySelector('[data-part="pan-business"]')).toHaveTextContent("Change");
  });
});

describe("review of a2846a45: an answer that opens another step first loses nothing", () => {
  it("A4: the GST number typed is kept when a PAN mismatch opens the PAN step and then the GST step comes back", () => {
    const biz = (panCheck: KycStatus["panCheck"]): KycStatus => ({ ...STATUS("business"), step: "gst", steps: { pan: true, aadhaar: true, gst: false }, panCheck });
    const { rerender } = render(<VerifyBusiness words={WORDS} status={biz("matched")} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    fireEvent.change(screen.getByLabelText("GST number"), { target: { value: "37ABCDE1234F1Z5" } });
    rerender(<VerifyBusiness words={WORDS} status={biz("name_mismatch")} own={OWN} canEdit actions={actionsFor({ status: vi.fn(async () => biz("name_mismatch")) })} buyHref="/b" />);
    window.dispatchEvent(new Event("focus"));
    return waitFor(() => expect(document.querySelector('[data-doc="pan"] [data-part="doc-pan"]')).not.toBeNull()).then(async () => {
      rerender(<VerifyBusiness words={WORDS} status={biz("matched")} own={OWN} canEdit actions={actionsFor({ status: vi.fn(async () => biz("matched")) })} buyHref="/b" />);
      window.dispatchEvent(new Event("focus"));
      await waitFor(() => expect(screen.getByLabelText("GST number")).toHaveValue("37ABCDE1234F1Z5"));
    });
  });
});

describe("review of 5d422330: a kept file is never sent unseen, and an old status answer never wins", () => {
  const biz = (panCheck: KycStatus["panCheck"], gstDone = false): KycStatus => ({ ...STATUS("business"), step: "gst", steps: { pan: true, aadhaar: true, gst: gstDone }, panCheck });
  it("A5 (GST): after a redone PAN the GST step shows the kept file by name with 'choose another'", async () => {
    const { rerender } = render(<VerifyBusiness words={WORDS} status={biz("matched")} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    fireEvent.change(screen.getByLabelText("GST number"), { target: { value: "37ABCDE1234F1Z5" } });
    fireEvent.change(screen.getByLabelText("GST certificate (photo or PDF)"), { target: { files: [new File([new Uint8Array([1])], "gst-old.pdf", { type: "application/pdf" })] } });
    expect(document.querySelector('[data-part="kept-file"]')).toBeNull();
    rerender(<VerifyBusiness words={WORDS} status={biz("name_mismatch")} own={OWN} canEdit actions={actionsFor({ status: vi.fn(async () => biz("name_mismatch")) })} buyHref="/b" />);
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => expect(document.querySelector('[data-doc="pan"] [data-part="doc-pan"]')).not.toBeNull());
    rerender(<VerifyBusiness words={WORDS} status={biz("matched")} own={OWN} canEdit actions={actionsFor({ status: vi.fn(async () => biz("matched")) })} buyHref="/b" />);
    window.dispatchEvent(new Event("focus"));
    expect(await screen.findByText("Kept from before: gst-old.pdf. Choose another file to replace it.")).toBeInTheDocument();
  });
  it("A5 (PAN): a PAN step that went through and is opened again by a mismatch starts empty (no old picture can go out)", async () => {
    const after = { ...STATUS("individual"), step: "aadhaar", steps: { pan: true, aadhaar: false }, panCheck: "name_mismatch" as const };
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, data: after }) })));
    render(<VerifyBusiness words={WORDS} status={STATUS("individual")} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    fill("15", "08", "1975");
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(document.querySelector('[data-part="pan-check"]')).not.toBeNull());
    expect(document.querySelector('[data-part="kept-file"]')).toBeNull();
    expect(screen.getByLabelText("PAN number")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
  });
  it("A6 (PAN): a status read asked before the PAN was saved, arriving after it, does not bring the PAN step back", async () => {
    let answer: (s: KycStatus) => void = () => undefined;
    const late = vi.fn(() => new Promise<KycStatus>((r) => (answer = r)));
    const saved = { ...STATUS("individual"), step: "aadhaar", steps: { pan: true, aadhaar: false } };
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, data: saved }) })));
    render(<VerifyBusiness words={WORDS} status={STATUS("individual")} own={OWN} canEdit actions={actionsFor({ status: late, pan: vi.fn(async () => ({ ok: true as const, data: STATUS("individual") })) })} buyHref="/b" />);
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => expect(late).toHaveBeenCalled());
    fill("15", "08", "1975");
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(document.querySelector('[data-doc="pan"]')).toHaveAttribute("data-done"));
    answer(STATUS("individual"));
    await new Promise((r) => setTimeout(r, 0));
    expect(document.querySelector('[data-doc="pan"]')).toHaveAttribute("data-done");
  });
});
