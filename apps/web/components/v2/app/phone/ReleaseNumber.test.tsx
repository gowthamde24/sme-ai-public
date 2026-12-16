import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";

import { ReleaseNumber } from "./ReleaseNumber";

const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("rel.") || k.startsWith("pick.err.")));
afterEach(cleanup);

describe("Release this number (owner, 15 Dec 2026)", () => {
  it("says what happens, asks to type the number, and releases only when the digits match", async () => {
    const release = vi.fn(async () => ({ ok: true as const, state: "released" as const }));
    render(<ReleaseNumber words={WORDS} display="+91 79695 31357" release={release} />);
    fireEvent.click(screen.getByRole("button", { name: "Release this number" }));
    expect(screen.getByText("Your number stops answering now. This month's rent is not refunded. You can get another number later.")).toBeInTheDocument();
    const go = screen.getByRole("button", { name: "Release now" });
    expect(go).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Type the number to confirm/), { target: { value: "79695 31358" } });
    expect(go).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Type the number to confirm/), { target: { value: "7969531357" } });
    expect(go).toBeEnabled();
    fireEvent.click(go);
    await waitFor(() => expect(release).toHaveBeenCalledWith("7969531357"));
    expect(await screen.findByRole("status")).toHaveTextContent("Your number is released. It no longer answers calls.");
  });
  it("a release we finish by hand says so; a refusal is said in plain words and the number stays", async () => {
    const pending = vi.fn(async () => ({ ok: true as const, state: "release_pending" as const }));
    render(<ReleaseNumber words={WORDS} display="+91 79695 31357" release={pending} />);
    fireEvent.click(screen.getByRole("button", { name: "Release this number" }));
    fireEvent.change(screen.getByLabelText(/Type the number to confirm/), { target: { value: "+91 79695 31357" } });
    fireEvent.click(screen.getByRole("button", { name: "Release now" }));
    expect(await screen.findByRole("status")).toHaveTextContent("We are finishing this for you.");
    cleanup();
    const stepUp = vi.fn(async () => ({ ok: false as const, error: "step_up" as const }));
    render(<ReleaseNumber words={WORDS} display="+91 79695 31357" release={stepUp} />);
    fireEvent.click(screen.getByRole("button", { name: "Release this number" }));
    fireEvent.change(screen.getByLabelText(/Type the number to confirm/), { target: { value: "7969531357" } });
    fireEvent.click(screen.getByRole("button", { name: "Release now" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Sign in again with your second code");
    fireEvent.click(screen.getByRole("button", { name: "Keep my number" }));
    expect(screen.queryByRole("button", { name: "Release now" })).toBeNull();
  });
});
