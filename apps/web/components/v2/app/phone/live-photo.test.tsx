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
    const input = screen.getByLabelText("Take the photo now (front camera)");
    expect(input).toHaveAttribute("capture", "user");
    expect(screen.getByLabelText("Or choose a photo you already have (JPEG, PNG or WebP)")).not.toHaveAttribute("capture");
    fireEvent.change(input, { target: { files: [new File([new Uint8Array(1)], "a.pdf", { type: "application/pdf" })] } });
    expect(await screen.findByText("Choose a photo: JPEG, PNG or WebP (not a PDF).")).toBeInTheDocument();
    const big = new File([new Uint8Array(1)], "big.jpg", { type: "image/jpeg" });
    Object.defineProperty(big, "size", { value: 6 * 1024 * 1024 });
    fireEvent.change(input, { target: { files: [big] } }); // this test browser cannot draw a picture: the file stays as it is and the size check speaks
    expect(await screen.findByText("That photo is bigger than 5 MB.")).toBeInTheDocument();
    fireEvent.change(input, { target: { files: [new File([new Uint8Array([1, 2])], "me.webp", { type: "image/webp" })] } });
    await waitFor(() => expect(document.querySelector('[data-part="send-selfie"]')).toBeEnabled());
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

describe("review of the batch: no way to get stuck", () => {
  it("1. after a photo went through, 'being checked' holds even if the answer still says none (no loop)", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, data: DONE({ state: "none", reason: null }) }) })));
    draw(DONE({ state: "none", reason: null }));
    fireEvent.change(screen.getByLabelText("Take the photo now (front camera)"), { target: { files: [new File([new Uint8Array([1])], "me.jpg", { type: "image/jpeg" })] } });
    await waitFor(() => expect(document.querySelector('[data-part="send-selfie"]')).toBeEnabled());
    fireEvent.click(document.querySelector('[data-part="send-selfie"]') as HTMLElement);
    expect(await screen.findByText("Your live photo is being checked. You can go on meanwhile; nothing waits for it.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Take the photo now (front camera)")).toBeNull();
  });
  it("4. a later answer with only the photo changed (rejected) is drawn at once, without a reload", async () => {
    const a = { ...actionsFor(), status: vi.fn(async () => DONE({ state: "rejected", reason: "too_dark" }, "submitted")) } as unknown as VerifyActions;
    render(<VerifyBusiness words={WORDS} status={DONE({ state: "pending", reason: null }, "submitted")} own={OWN} canEdit actions={a} buyHref="/b" />);
    window.dispatchEvent(new Event("focus"));
    expect(await screen.findByText(/It was too dark/)).toBeInTheDocument();
  });
  it("5. the picture is made smaller in the browser before it is sent", async () => {
    const { shrinkPhoto } = await import("./KycFlow");
    vi.stubGlobal("createImageBitmap", vi.fn(async () => ({ width: 4000, height: 3000 })));
    const ctx = { drawImage: vi.fn() };
    const getContext = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
    const toBlob = vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (this: HTMLCanvasElement, cb: BlobCallback) {
      cb(new Blob([new Uint8Array(10)], { type: "image/jpeg" }));
    });
    const big = new File([new Uint8Array(1)], "IMG_1.jpg", { type: "image/jpeg" });
    Object.defineProperty(big, "size", { value: 9 * 1024 * 1024 });
    const out = await shrinkPhoto(big);
    expect(out.type).toBe("image/jpeg");
    expect(out.size).toBe(10);
    expect(ctx.drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 1600, 1200);
    getContext.mockRestore();
    toBlob.mockRestore();
  });
});

describe("review of a2846a45: the photo step never gets stuck in 'being checked'", () => {
  const jpg = (name = "me.jpg") => new File([new Uint8Array([1])], name, { type: "image/jpeg" });
  const sendPhoto = async () => {
    fireEvent.change(screen.getByLabelText("Take the photo now (front camera)"), { target: { files: [jpg()] } });
    await waitFor(() => expect(document.querySelector('[data-part="send-selfie"]')).toBeEnabled());
    fireEvent.click(document.querySelector('[data-part="send-selfie"]') as HTMLElement);
    await screen.findByText("Your live photo is being checked. You can go on meanwhile; nothing waits for it.");
  };
  it("A1a: the status never names the photo; submit asks for it again: the upload is offered again", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, data: DONE(undefined) }) })));
    const a = { ...actionsFor(), submit: vi.fn(async () => ({ ok: false, error: "refused", reason: "live_photo_needed" })) } as unknown as VerifyActions;
    render(<VerifyBusiness words={WORDS} status={DONE(undefined)} own={OWN} canEdit actions={a} buyHref="/b" />);
    fireEvent.click(document.querySelector('[data-part="submit"]') as HTMLElement);
    await screen.findByLabelText("Take the photo now (front camera)");
    await sendPhoto();
    fireEvent.click(document.querySelector('[data-part="submit"]') as HTMLElement);
    expect(await screen.findByLabelText("Take the photo now (front camera)")).toBeInTheDocument();
  });
  it("A1b: rejected, a new photo sent, the answer still says the old rejected, then pending, then rejected again: the refusal shows", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, data: DONE({ state: "rejected", reason: "too_dark" }) }) })));
    const { rerender } = render(<VerifyBusiness words={WORDS} status={DONE({ state: "rejected", reason: "too_dark" })} own={OWN} canEdit actions={actionsFor()} buyHref="/b" />);
    await sendPhoto();
    const poll = (s: KycStatus) => {
      const a = { ...actionsFor(), status: vi.fn(async () => s) } as unknown as VerifyActions;
      rerender(<VerifyBusiness words={WORDS} status={DONE({ state: "rejected", reason: "too_dark" })} own={OWN} canEdit actions={a} buyHref="/b" />);
      window.dispatchEvent(new Event("focus"));
    };
    poll(DONE({ state: "pending", reason: null }));
    await waitFor(() => expect(document.querySelector('[data-part="live-photo"]')).toHaveAttribute("data-state", "pending"));
    poll(DONE({ state: "rejected", reason: "too_dark" }));
    expect(await screen.findByText(/It was too dark/)).toBeInTheDocument();
    expect(screen.getByLabelText("Take the photo now (front camera)")).toBeInTheDocument();
  });
  it("A3: a big photo still being made smaller never replaces a later, small choice", async () => {
    let release: (v: unknown) => void = () => undefined;
    vi.stubGlobal("createImageBitmap", vi.fn(() => new Promise((r) => (release = r))));
    const getContext = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({ drawImage: vi.fn() } as unknown as CanvasRenderingContext2D);
    const toBlob = vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (this: HTMLCanvasElement, cb: BlobCallback) {
      cb(new Blob([new Uint8Array(99)], { type: "image/jpeg" }));
    });
    const up = vi.fn(async () => ({ json: async () => ({ ok: true, data: DONE({ state: "pending", reason: null }) }) }));
    vi.stubGlobal("fetch", up);
    draw(DONE({ state: "none", reason: null }));
    const big = new File([new Uint8Array(1)], "big.jpg", { type: "image/jpeg" });
    Object.defineProperty(big, "size", { value: 9 * 1024 * 1024 });
    const input = screen.getByLabelText("Or choose a photo you already have (JPEG, PNG or WebP)");
    fireEvent.change(input, { target: { files: [big] } });
    fireEvent.change(input, { target: { files: [jpg("small.jpg")] } });
    await waitFor(() => expect(document.querySelector('[data-part="send-selfie"]')).toBeEnabled());
    release({ width: 4000, height: 3000, close: vi.fn() });
    await new Promise((r) => setTimeout(r, 0));
    fireEvent.click(document.querySelector('[data-part="send-selfie"]') as HTMLElement);
    await waitFor(() => expect(up).toHaveBeenCalled());
    const sent = ((up.mock.calls[0] as unknown as [string, { body: FormData }])[1].body.get("file") as File).name;
    expect(sent).toBe("small.jpg");
    getContext.mockRestore();
    toBlob.mockRestore();
  });
});

describe("review of 5d422330: an old status answer never brings the photo form back", () => {
  it("A6 (photo): a read asked before the upload, arriving after it, is dropped", async () => {
    let answer: (s: KycStatus) => void = () => undefined;
    const late = vi.fn(() => new Promise<KycStatus>((r) => (answer = r)));
    vi.stubGlobal("fetch", vi.fn(async () => ({ json: async () => ({ ok: true, data: DONE({ state: "pending", reason: null }) }) })));
    const a = { ...actionsFor(), status: late } as unknown as VerifyActions;
    render(<VerifyBusiness words={WORDS} status={DONE({ state: "none", reason: null })} own={OWN} canEdit actions={a} buyHref="/b" />);
    window.dispatchEvent(new Event("focus"));
    await waitFor(() => expect(late).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Take the photo now (front camera)"), { target: { files: [new File([new Uint8Array([1])], "me.jpg", { type: "image/jpeg" })] } });
    await waitFor(() => expect(document.querySelector('[data-part="send-selfie"]')).toBeEnabled());
    fireEvent.click(document.querySelector('[data-part="send-selfie"]') as HTMLElement);
    await screen.findByText("Your live photo is being checked. You can go on meanwhile; nothing waits for it.");
    answer(DONE({ state: "none", reason: null }));
    await new Promise((r) => setTimeout(r, 0));
    expect(screen.queryByLabelText("Take the photo now (front camera)")).toBeNull();
  });
});
