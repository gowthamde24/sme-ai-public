import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { appDict } from "@/i18n/app";

import { CampaignOverview } from "./CampaignOverview";

const words = appDict("en") as Record<string, string>;
const campaign = { id: "33333333-3333-3333-3333-333333333333", status: "approved", issues: [], issue_text: {}, message_text: "Hello", language: "en", steps: [{ offset_days: 0, time: "10:00" }], call_after_step: null, call_wait_hours: 0 } as never;
afterEach(cleanup);

it("does not offer call settings of its own: no call reads them", () => {
  render(<CampaignOverview base="/app/tenants/t" campaign={campaign} words={words} canEdit />);
  expect(document.querySelector("[data-part='campaign-calls']")).toBeNull();
  expect(document.querySelector("a[href*='call-settings']")).toBeNull();
  expect(screen.getByText("Hello")).toBeInTheDocument();
});
