import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";

import { ShowItem } from "./ShowItem";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

it.each([
  ["en", "Show to customers"],
  ["te", "కస్టమర్లకు చూపించండి"],
  ["hi", "ग्राहकों को दिखाएं"],
  ["kn", "ಗ್ರಾಹಕರಿಗೆ ತೋರಿಸಿ"],
] as const)("%s: nothing is shown until the button is pressed; then the page is read again", async (lang, name) => {
  const show = vi.fn(async () => ({ ok: true as const, item: {} as never }));
  render(<ShowItem show={show} words={appDict(lang) as Record<string, string>} href="/x" />);
  expect(show).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => expect(router.refresh).toHaveBeenCalledOnce());
  expect(show).toHaveBeenCalledOnce();
  expect(router.replace).toHaveBeenCalledWith("/x?saved=1");
});

it("a refusal is said, and the button can be pressed again", async () => {
  render(<ShowItem show={async () => ({ ok: false, error: "Add a photo first." })} words={appDict("en") as Record<string, string>} href="/x" />);
  fireEvent.click(screen.getByRole("button", { name: "Show to customers" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Add a photo first.");
  expect(router.replace).not.toHaveBeenCalled();
  await waitFor(() => expect(screen.getByRole("button", { name: "Show to customers" })).toBeEnabled());
});
