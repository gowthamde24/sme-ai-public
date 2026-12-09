import { describe, expect, it, vi } from "vitest";

const asked: string[] = [];
vi.mock("./client", async (orig) => ({ ...(await orig<typeof import("./client")>()), apiRequest: async (path: string) => { asked.push(path); throw new Error("stop here"); } }));

import { getNotify, putChannel } from "./commerce-notify";
import { getPage } from "./crm-push";
import { languageParam } from "./language-param";
import { getPortals } from "./source-cards";

describe("the language the connector, lead-source and chat-channel routes are asked in", () => {
  it.each(["te", "hi", "kn"])("%s: asked in that language", (lang) => {
    expect(languageParam(lang)).toBe(`?language=${lang}`);
  });
  it("English, no language, Tamil or a word it does not know: nothing is added, so the API answers as before", () => {
    for (const v of [undefined, "en", "ta", "xx", "te&x=1", ""]) expect(languageParam(v), String(v)).toBe("");
  });
  it("the Connectors page, the portals and the chat channels (read and save) carry the language they are given, and nothing without it", async () => {
    const T = "11111111-1111-4111-8111-111111111111";
    const run = async (lang?: string) => {
      asked.length = 0;
      await getPage("t", T, lang).catch(() => null);
      await getPortals("t", T, lang).catch(() => null);
      await getNotify("t", T, lang).catch(() => null);
      await putChannel("t", T, "slack", { label: "x" }, lang).catch(() => null);
      return [...asked];
    };
    const hindi = await run("hi");
    expect(hindi).toHaveLength(4);
    for (const path of hindi) expect(path.endsWith("?language=hi"), path).toBe(true);
    for (const path of await run()) expect(path.includes("language"), path).toBe(false);
  });
});
