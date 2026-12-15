import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const loadPixel = vi.fn();
const revokePixel = vi.fn();
const trackLead = vi.fn();
vi.mock("@/lib/ads/meta-pixel", () => ({ loadPixel: (...a: unknown[]) => loadPixel(...a), revokePixel: () => revokePixel(), trackLead: (id: string) => trackLead(id), newEventId: () => "7c0e2f6a-1111-2222-3333-444455556666" }));

import { SignupAdTick } from "./ad-tick";

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  document.cookie = "sme_ad_signup=; Max-Age=0; Path=/";
});

describe("the sign-up form's optional Meta tick", () => {
  it("is unticked, and nothing runs or is kept before the tick", () => {
    render(<SignupAdTick pixelId="123" label="Tell Meta that I signed up (optional)." />);
    expect(screen.getByRole("checkbox")).not.toBeChecked();
    expect(loadPixel).not.toHaveBeenCalled();
    expect(document.cookie).not.toContain("sme_ad_signup");
  });
  it("ticked: the pixel loads, the id is kept, the next sign-up press sends ONE Lead with that id; unticked: the pixel stops and the cookie goes", () => {
    render(
      <>
        <SignupAdTick pixelId="123" label="Tell Meta" />
        <form onSubmit={(e) => e.preventDefault()}><button type="submit">Create account</button></form>
      </>,
    );
    fireEvent.click(screen.getByRole("checkbox"));
    expect(loadPixel).toHaveBeenCalledWith("123");
    expect(document.cookie).toContain("sme_ad_signup=7c0e2f6a-1111-2222-3333-444455556666|");
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(trackLead).toHaveBeenCalledTimes(1);
    expect(trackLead).toHaveBeenCalledWith("7c0e2f6a-1111-2222-3333-444455556666");
    fireEvent.click(screen.getByRole("checkbox"));
    expect(revokePixel).toHaveBeenCalled();
    expect(document.cookie).not.toContain("sme_ad_signup=7c0e");
  });
});
