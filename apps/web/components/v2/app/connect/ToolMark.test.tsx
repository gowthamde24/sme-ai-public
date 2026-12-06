import { cleanup, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import { MARK_PATHS } from "@/lib/connectors/marks";
import { LETTERED, markOf } from "@/lib/connectors/tool-marks";

import { ToolMark } from "./ToolMark";

afterEach(cleanup);
const WEB = path.resolve(import.meta.dirname, "../../../..");

describe("every tool has its own mark: one tile style, local files only", () => {
  it("a brand with a mark draws it inside a square tile named after the tool; the mark is hidden from readers, the tile is the one picture", () => {
    render(<ToolMark id="hubspot" name="HubSpot" />);
    const tile = screen.getByRole("img", { name: "HubSpot" });
    expect(tile).toHaveAttribute("data-mark", "path");
    expect(tile.className).toContain("size-10");
    expect(tile.className).toContain("rounded-lg");
    const svg = tile.querySelector("svg") as SVGElement;
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).toHaveAttribute("viewBox", "0 0 24 24");
    expect(svg.querySelector("path")?.getAttribute("d")).toBe(MARK_PATHS.hubspot);
  });
  it("the tile uses the text colour for the mark (so it reads in light and dark) and nothing is loaded from another address", () => {
    render(<ToolMark id="notion" name="Notion" />);
    const html = document.body.innerHTML;
    expect(html).toContain("fill-current");
    expect(html).not.toMatch(/https?:|<img|url\(/);
  });
  it("a brand the set has no mark for gets a LETTERED tile in the same style; a thing that is not a brand gets a plain icon", () => {
    for (const [id, name, letter] of [["salesforce", "Salesforce", "S"], ["pipedrive", "Pipedrive", "P"], ["leadsquared", "LeadSquared", "L"], ["bitrix24", "Bitrix24", "B"], ["calcom", "Cal.com", "C"], ["indiamart", "IndiaMART", "I"], ["justdial", "JustDial", "J"], ["kylas", "Kylas", "K"]]) {
      cleanup();
      render(<ToolMark id={id} name={name} />);
      const tile = screen.getByRole("img", { name });
      expect(tile).toHaveAttribute("data-mark", "letter");
      expect(tile).toHaveTextContent(letter);
      expect(tile.className).toContain("size-10");
    }
    for (const id of ["website", "files", "email_forward", "missed_calls", "google_contacts"]) {
      cleanup();
      render(<ToolMark id={id} name="x" />);
      expect(screen.getByRole("img", { name: "x" })).toHaveAttribute("data-mark", "icon");
    }
  });
  it("the tools named in the owner's list have a mark or a lettered tile, never a blank", () => {
    const keys = ["hubspot", "zoho_crm", "salesforce", "pipedrive", "freshsales", "leadsquared", "selldo", "kylas", "bitrix24", "airtable", "notion", "google_sheets", "google_calendar", "google_contacts", "meta", "google_ads", "whatsapp", "indiamart", "email_forward", "files", "calendly", "calcom", "shopify", "woocommerce", "slack", "telegram", "website"];
    for (const k of keys) {
      const m = markOf(k, k);
      expect(m.kind === "path" ? m.d.length : m.kind === "letter" ? m.text.length : 1, k).toBeGreaterThan(0);
    }
    for (const k of LETTERED) expect(markOf(k, k).kind, k).toBe("letter");
  });
  it("the marks file holds only paths, from one source, small, with no address in any path", () => {
    const text = readFileSync(path.join(WEB, "lib/connectors/marks.ts"), "utf8");
    expect(text).toContain("simple-icons");
    expect(text).toContain("CC0-1.0");
    for (const [slug, d] of Object.entries(MARK_PATHS)) {
      expect(d, slug).toMatch(/^M[0-9A-Za-z .,\-]+$/);
      expect(d.length, slug).toBeLessThan(4000);
    }
    expect(Object.keys(MARK_PATHS).length).toBeGreaterThanOrEqual(14);
    expect(text.length).toBeLessThan(24_000);
  });
});
