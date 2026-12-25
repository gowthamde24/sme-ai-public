import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));

import { appDict } from "@/i18n/app";
import { parseStatus, type KycStatus, type LivePhoto } from "@/lib/api/business-kyc";
import type { OwnNumber } from "@/lib/phone-picker/types";

import { VerifyBusiness, type VerifyActions } from "./VerifyBusiness";

/** VoiceLink's last step, a live photo (selfie), 25 Dec 2026: front camera on a phone, a file on a computer; JPEG, PNG or WebP up to 5 MB; none, pending, approved, rejected. Names to be confirmed with the API. */
const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("pick.")));
const OWN: OwnNumber = { number: "+919429492465", display: "+91 94294 92465", type: "mobile", state: "calls_off", label: null };
const DONE = (photo: LivePhoto | undefined, state: KycStatus["state"] = "in_progress"): KycStatus => ({ state, accountType: "individual", step: "complete", steps: { pan: true, aadhaar: true }, missing: [], reason: null, ...(photo ? { livePhoto: photo } : {}) });
const actionsFor = (): VerifyActions => ({
  status: vi.fn(async () => null),
  start: vi.fn(),
  details: vi.fn(),
  pan: vi.fn(),
  gst: vi.fn(),
  aadhaar: vi.fn(),
  submit: vi.fn(async () => ({ ok: true as const, data: DONE(undefined, "submitted") })),
  uploadUrl: "/up",
}) as unknown as VerifyActions;
const draw = (s: KycStatus) => render(<VerifyBusiness words={WORDS} status={s} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the live photo status from the API", () => {
  it("reads live_photo {state, reason}; an unknown state or a free-text reason is dropped", () => {
    const base = { state: "in_progress", account_type: "individual", step: "complete", steps: {}, missing: [], reason: null };
    expect(parseStatus({ ...base, live_photo: { state: "rejected", reason: "no_match" } }).livePhoto).toEqual({ state: "rejected", reason: "no_match" });
    expect(parseStatus({ ...base, live_photo: { state: "rejected", reason: "face_not_clear" } }).livePhoto).toEqual({ state: "rejected", reason: null });
    expect(parseStatus({ ...base, live_photo: { state: "pending", reason: "x" } }).livePhoto).toEqual({ state: "pending", reason: null });
    expect(parseStatus({ ...base, live_photo: { state: "weird" } }).livePhoto).toBeUndefined();
    expect(parseStatus(base).livePhoto).toBeUndefined();
  });
});

describe("the live photo step", () => {
  it("an API without the step: nothing about a selfie", () => {
    draw(DONE(undefined));
    expect(document.querySelector('[data-part="live-photo"]')).toBeNull();
  });
  it("none: the front camera on a phone (capture=user), photos only; a PDF or a file over 5 MB is refused here; a good photo goes as type live_photo", async () => {
    const up = vi.fn(async () => ({ json: async () => ({ ok: true, data: DONE({ state: "pending", reason: null }) }) }));
    vi.stubGlobal("fetch", up);
    draw(DONE({ state: "none", reason: null }));
    const input = screen.getByLabelText("Take or choose the photo (JPEG, PNG or WebP, up to 5 MB)");
    expect(input).toHaveAttribute("capture", "user");
    expect(input).toHaveAttribute("accept", "image/jpeg,image/png,image/webp");
    fireEvent.change(input, { target: { files: [new File([new Uint8Array(1)], "a.pdf", { type: "application/pdf" })] } });
    expect(screen.getByText("Choose a photo: JPEG, PNG or WebP (not a PDF).")).toBeInTheDocument();
    const big = new File([new Uint8Array(1)], "big.jpg", { type: "image/jpeg" });
    Object.defineProperty(big, "size", { value: 6 * 1024 * 1024 });
    fireEvent.change(input, { target: { files: [big] } });
    expect(screen.getByText("That photo is bigger than 5 MB.")).toBeInTheDocument();
    fireEvent.change(input, { target: { files: [new File([new Uint8Array([1, 2])], "me.webp", { type: "image/webp" })] } });
    fireEvent.click(document.querySelector('[data-part="send-selfie"]') as HTMLElement);
    await waitFor(() => expect(up).toHaveBeenCalledWith("/up", expect.objectContaining({ method: "POST" })));
    const form = (up.mock.calls[0] as unknown as [string, { body: FormData }])[1].body;
    expect(form.get("type")).toBe("live_photo");
    expect(await screen.findByText("Your live photo is being checked. You can go on meanwhile; nothing waits for it.")).toBeInTheDocument();
  });
  it("pending and approved are said; rejected asks for a new one; after the papers were sent it shows under step 4", () => {
    draw(DONE({ state: "approved", reason: null }));
    expect(screen.getByText("Your live photo is accepted.")).toBeInTheDocument();
    cleanup();
    draw(DONE({ state: "rejected", reason: null }));
    expect(screen.getByRole("alert")).toHaveTextContent("The phone service did not accept the photo. Please take a new one. Please try once more in good light.");
    cleanup();
    draw(DONE({ state: "rejected", reason: "too_dark" }));
    expect(screen.getByRole("alert")).toHaveTextContent("It was too dark: stand facing a window or a light.");
    cleanup();
    draw(DONE({ state: "pending", reason: null }, "submitted"));
    expect(document.querySelector('[data-step="4"] [data-part="live-photo"]')).toHaveAttribute("data-state", "pending");
  });
});

describe("submit's new answers (C1, 25 Dec 2026)", () => {
  const submitWith = (r: unknown) => ({ ...actionsFor(), submit: vi.fn(async () => r) }) as unknown as VerifyActions;
  it("live_photo_needed with no live_photo in the status: the photo step is offered", async () => {
    render(<VerifyBusiness words={WORDS} status={DONE(undefined)} own={OWN} canEdit actions={submitWith({ ok: false, error: "refused", reason: "live_photo_needed" })} buyHref="/b" />);
    fireEvent.click(document.querySelector('[data-part="submit"]') as HTMLElement);
    expect(await screen.findByText("The phone service also needs a live photo (selfie) of you. Take it below.")).toBeInTheDocument();
    expect(document.querySelector('[data-part="live-photo"]')).toHaveAttribute("data-state", "none");
  });
  it("photo_already_sent is said as being checked, not as a fault; unavailable says try again, nothing lost, no supplier name", async () => {
    render(<VerifyBusiness words={WORDS} status={DONE(undefined)} own={OWN} canEdit actions={submitWith({ ok: false, error: "refused", reason: "photo_already_sent" })} buyHref="/b" />);
    fireEvent.click(document.querySelector('[data-part="submit"]') as HTMLElement);
    const note = await screen.findByText("Your photo was already sent and is being checked. Nothing more to do now.");
    expect(note.closest('[role="status"]')).not.toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    cleanup();
    render(<VerifyBusiness words={WORDS} status={DONE(undefined)} own={OWN} canEdit actions={submitWith({ ok: false, error: "down", reason: "unavailable" })} buyHref="/b" />);
    fireEvent.click(document.querySelector('[data-part="submit"]') as HTMLElement);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The phone service does not answer right now. Please try again in a few minutes. Nothing is lost.");
    expect(alert.textContent).not.toMatch(/VoiceLink/);
  });
});
