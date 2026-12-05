import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { SETUP_TOOLS, setupHref, setupName } from "@/lib/connectors/setup-help";

import { SetUpForMe } from "./SetUpForMe";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("crm.setup.")));

describe("Have us set it up: one plain link to our support chat, the tool named from a closed list", () => {
  it("is one link in its own tab that opens the support chat for the tool", () => {
    render(<SetUpForMe tool="hubspot" words={words} />);
    const link = screen.getByRole("link", { name: /Have us set it up/ });
    expect(link).toHaveAttribute("href", "/app/support/whatsapp?page=connectors&tool=hubspot");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
    expect(link).toHaveAccessibleName("Have us set it up (Opens WhatsApp with a message to us.)");
    expect(link.className).toContain("min-h-11");
  });
  it("a tool that is not on the list opens the plain support chat, and a made-up name never reaches the address", () => {
    for (const bad of ["<script>", "hubspot&text=x", "constructor", "__proto__", ""]) {
      expect(setupHref(bad), bad).toBe("/app/support/whatsapp?page=connectors");
      expect(setupName(bad), bad).toBeNull();
    }
    expect(setupName(null)).toBeNull();
    expect(setupName("pipedrive")).toBe("Pipedrive");
  });
  it("every tool the Connect page can show is on the list", () => {
    for (const k of ["hubspot", "zoho_crm", "salesforce", "pipedrive", "freshsales", "leadsquared", "selldo", "kylas", "bitrix24", "airtable", "notion", "google_sheets", "sheet", "form", "facebook", "whatsapp", "google_ads", "indiamart", "portals", "files", "missed_calls", "click_whatsapp", "google_calendar", "calendly", "calcom"]) expect(SETUP_TOOLS, k).toHaveProperty(k);
  });
});
