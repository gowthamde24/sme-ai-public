import { afterEach, describe, expect, it, vi } from "vitest";

const jar: Record<string, string> = {};
vi.mock("next/headers", () => ({ cookies: async () => ({ get: (k: string) => (k in jar ? { value: jar[k] } : undefined) }) }));

const asked: string[] = [];
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: async (path: string) => { asked.push(path); throw new Error("stop here"); } }));

import { getNotify, putChannel } from "./commerce-notify";
import { getPage } from "./crm-push";
import { languageQuery } from "./language-query";
import { getPortals } from "./source-cards";

afterEach(() => {
  for (const k of Object.keys(jar)) delete jar[k];
});

describe("the language the connector, lead-source and chat-channel routes are asked in", () => {
  it.each(["te", "hi", "kn"])("%s: asked in that language", async (lang) => {
    jar.sme_lang = lang;
    expect(await languageQuery()).toBe(`?language=${lang}`);
  });
  it("English, no choice, Tamil or a word it does not know: no query, so the API answers as before", async () => {
    expect(await languageQuery()).toBe("");
    for (const v of ["en", "ta", "xx", "te&x=1"]) {
      jar.sme_lang = v;
      expect(await languageQuery(), v).toBe("");
    }
  });
  it("the Connectors page, the portals and the chat channels (read and save) are asked in the person's language, and in English without it", async () => {
    const T = "11111111-1111-4111-8111-111111111111";
    const run = async () => {
      asked.length = 0;
      await getPage("t", T).catch(() => null);
      await getPortals("t", T).catch(() => null);
      await getNotify("t", T).catch(() => null);
      await putChannel("t", T, "slack", { label: "x" }).catch(() => null);
      return [...asked];
    };
    jar.sme_lang = "hi";
    const hindi = await run();
    expect(hindi).toHaveLength(4);
    for (const path of hindi) expect(path.endsWith("?language=hi"), path).toBe(true);
    delete jar.sme_lang;
    const english = await run();
    for (const path of english) expect(path.includes("language"), path).toBe(false);
  });
});
