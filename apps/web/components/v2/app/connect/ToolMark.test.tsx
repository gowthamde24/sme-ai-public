import fs from "node:fs";
import path from "node:path";
import { cleanup, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { afterEach, describe, expect, it } from "vitest";

import { MARK_PATHS } from "@/lib/connectors/marks";
import { COLOUR_FILES, HELD_FOR_PERMISSION, LETTERED, markOf } from "@/lib/connectors/tool-marks";

import { ToolMark } from "./ToolMark";

afterEach(cleanup);
const WEB = path.resolve(import.meta.dirname, "../../../..");

describe("every tool has its own mark: one tile style, local files only", () => {
  it("a brand with a mark draws it inside a square tile named after the tool; the mark is hidden from readers, the tile is the one picture", () => {
    render(<ToolMark id="airtable" name="Airtable" />);
    const tile = screen.getByRole("img", { name: "Airtable" });
    expect(tile).toHaveAttribute("data-mark", "path");
    expect(tile.className).toContain("size-10");
    expect(tile.className).toContain("rounded-lg");
    const svg = tile.querySelector("svg") as SVGElement;
    expect(svg).toHaveAttribute("aria-hidden", "true");
    expect(svg).toHaveAttribute("viewBox", "0 0 24 24");
    expect(svg.querySelector("path")?.getAttribute("d")).toBe(MARK_PATHS.airtable);
  });
  it("a one-colour mark is drawn in the BRAND's own colour (never black or the text colour) on a light tile, and nothing is loaded from another address", () => {
    render(<ToolMark id="airtable" name="Airtable" />);
    const html = document.body.innerHTML;
    expect(html).not.toContain("fill-current");
    expect(document.querySelector("svg")?.getAttribute("fill")).toBe("#18BFFF");
    expect(document.querySelector("[data-tool-mark]")?.className).toContain("bg-white");
    expect(html).not.toMatch(/https?:|url\(/);
    cleanup();
    render(<ToolMark id="notion" name="Notion" />);
    expect(document.querySelector("svg")?.getAttribute("fill")).toBe("#000000");
  });
  it("a vendor's OWN artwork (a Meta pack glyph, a brand download, an official app icon) is a small file of ours drawn at a fixed size on a light tile, named by the tile: no other address, no wording like official or partner", () => {
    for (const [id, name, src] of [["whatsapp", "WhatsApp", "/marks/whatsapp.svg"], ["facebook", "Facebook", "/marks/facebook.png"], ["instagram", "Instagram", "/marks/instagram.png"], ["hubspot", "HubSpot", "/marks/hubspot.png"], ["salesforce", "Salesforce", "/marks/salesforce.svg"]] as const) {
      cleanup();
      render(<ToolMark id={id} name={name} />);
      const tile = screen.getByRole("img", { name });
      expect(tile, id).toHaveAttribute("data-mark", "image");
      const img = tile.querySelector("img") as HTMLImageElement;
      expect(img.getAttribute("src"), id).toBe(src);
      expect(img.getAttribute("alt"), id).toBe("");
      expect(tile.className, id).toContain("bg-white");
    }
    expect(document.body.innerHTML).not.toMatch(/https?:|official|partner|endorse/i);
  });
  it("every file named in COLOUR_FILES exists under public/marks, is small, and is recorded with its source in docs/connectors-marks.md", () => {
    const docs = fs.readFileSync(path.resolve(import.meta.dirname, "../../../../../../docs/connectors-marks.md"), "utf8");
    for (const [key, src] of Object.entries(COLOUR_FILES)) {
      const file = path.resolve(import.meta.dirname, "../../../../public", src.replace(/^\//, ""));
      expect(fs.existsSync(file), `${key}: ${src}`).toBe(true);
      expect(fs.statSync(file).size, `${key} is small`).toBeLessThan(20_000);
      expect(docs, `${key}: ${src} is recorded in docs/connectors-marks.md`).toContain(src.replace("/marks/", ""));
    }
  });
  it("a brand whose vendor requires permission before its mark is shown (docs/connectors-marks.md) stays out of the brand-mark rules (HELD_FOR_PERMISSION); its tile is a picture WE drew of what the tool is, never a letter in a grey box and never the vendor's logo", () => {
    for (const [id, name, own] of [["google_sheets", "Google Sheets", "sheet"], ["sheets", "Sheets", "sheet"], ["google_calendar", "Google Calendar", "calendar"], ["google_ads", "Google Ads", "megaphone"]] as const) {
      cleanup();
      render(<ToolMark id={id} name={name} />);
      const tile = screen.getByRole("img", { name });
      expect(tile, id).toHaveAttribute("data-mark", "own");
      expect(tile.querySelector("svg"), id).not.toBeNull();
      expect(tile.textContent, id).toBe("");
      expect(markOf(id, name), id).toEqual({ kind: "own", name: own });
    }
    expect(HELD_FOR_PERMISSION).toContain("google_sheets");
    expect(HELD_FOR_PERMISSION).not.toContain("hubspot");
  });
  it("a tool with no brand mark in the set gets a picture we drew, in the same tile style (no letter box); a thing that is not a brand gets a plain icon", () => {
    for (const [id, name] of [["zoho_crm", "Zoho CRM"], ["freshsales", "Freshsales"], ["leadsquared", "LeadSquared"], ["kylas", "Kylas"], ["selldo", "Sell.do"], ["indiamart", "IndiaMART"], ["justdial", "JustDial"], ["slack", "Slack"]]) {
      cleanup();
      render(<ToolMark id={id} name={name} />);
      const tile = screen.getByRole("img", { name });
      expect(tile, id).toHaveAttribute("data-mark", "own");
      expect(tile.querySelector("svg"), id).not.toBeNull();
      expect(tile.className, id).toContain("size-10");
      expect(tile.className, id).toContain("bg-white");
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
    // every tool of the old lettered list has a drawn picture now; an unknown tool still gets its letter
    for (const k of LETTERED) expect(markOf(k, k).kind, k).toBe("own");
    expect(markOf("some_new_tool", "Newtool")).toEqual({ kind: "letter", text: "N" });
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
