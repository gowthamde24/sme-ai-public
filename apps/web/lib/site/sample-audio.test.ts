// @vitest-environment node
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { NextRequest } from "next/server";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

import { GET, POST } from "@/app/listen/[id]/route";
import { proxy } from "@/proxy";

import { createPlayLimiter, forgetSigningKey, fromOurPlayer, issueTicket, playKey, signingKey, ticketGood, TICKET_SECONDS } from "./sample-audio";
import { scramble } from "./scramble";

vi.mock("@/lib/supabase/proxy-session", () => ({ refreshSession: () => { throw new Error("not asked"); } }));

const SOUND = Buffer.from("ID3-this-stands-for-an-mp3-".repeat(40));
const OLD_CWD = process.cwd();
let dir: string;

beforeAll(() => {
  dir = fs.mkdtempSync(path.join(os.tmpdir(), "listen-"));
  fs.mkdirSync(path.join(dir, "sample-audio"));
  fs.writeFileSync(path.join(dir, "sample-audio", "manifest.json"), JSON.stringify({ version: 1, samples: [
    { file: "saree-te.mp3", language: "te", kind: "saree", slot: 1, seconds: 60, direction: "incoming", assistant: "Bhavani", approved: true },
    { file: "clinic-te.mp3", language: "te", kind: "clinic", slot: 2, seconds: 60, direction: "incoming", assistant: "Bhavani", approved: false },
  ] }));
  fs.writeFileSync(path.join(dir, "sample-audio", "saree-te.mp3"), SOUND);
  fs.writeFileSync(path.join(dir, "sample-audio", "clinic-te.mp3"), SOUND);
  process.chdir(dir);
  vi.stubEnv("SAMPLE_CALLS", "1");
  forgetSigningKey();
});
afterAll(() => { process.chdir(OLD_CWD); vi.unstubAllEnvs(); forgetSigningKey(); fs.rmSync(dir, { recursive: true, force: true }); });

const BROWSER = { "x-s19-play": "1", "sec-fetch-site": "same-origin", "sec-fetch-mode": "cors", "sec-fetch-dest": "empty", "x-forwarded-for": "203.0.113.9" };
const ask = (id: string, headers: Record<string, string> = BROWSER) => POST(new NextRequest(`http://site.test/listen/${id}`, { method: "POST", headers }), { params: Promise.resolve({ id }) });
const get = (id: string, ticket: string | null, headers: Record<string, string> = BROWSER) =>
  GET(new NextRequest(`http://site.test/listen/${id}${ticket === null ? "" : `?t=${ticket}`}`, { headers }), { params: Promise.resolve({ id }) });

describe("a sample call from the website", () => {
  it("gives a ticket and then the sound, scrambled: the bytes on the wire are not the file, and the page's side puts them back", async () => {
    const first = await ask("saree-te");
    expect(first.status).toBe(200);
    const { t, k } = (await first.json()) as { t: string; k: string };
    const second = await get("saree-te", t);
    expect(second.status).toBe(200);
    const wire = Buffer.from(await second.arrayBuffer());
    expect(wire).toHaveLength(SOUND.length);
    expect(wire.equals(SOUND)).toBe(false);
    expect(wire.includes(Buffer.from("ID3"))).toBe(false);
    expect(Buffer.from(scramble(wire, Buffer.from(k, "base64"))).equals(SOUND)).toBe(true);
    for (const res of [first, second]) {
      expect(res.headers.get("cache-control")).toBe("no-store");
      expect(res.headers.get("x-robots-tag")).toMatch(/noindex/);
      expect(res.headers.get("cross-origin-resource-policy")).toBe("same-origin");
    }
    expect(second.headers.get("content-type")).toBe("application/octet-stream");
    expect(second.headers.get("content-disposition")).toBeNull();
  });

  it("refuses a direct visit, a plain script, another site and an audio element", async () => {
    const ticket = issueTicket("saree-te");
    const refused: Record<string, string>[] = [
      {}, // curl
      { "sec-fetch-site": "none", "sec-fetch-mode": "navigate", "sec-fetch-dest": "document" }, // typed into the address bar
      { ...BROWSER, "x-s19-play": "" },
      { ...BROWSER, "sec-fetch-site": "cross-site" },
      { ...BROWSER, "sec-fetch-site": "same-site" },
      { ...BROWSER, "sec-fetch-mode": "no-cors", "sec-fetch-dest": "audio" },
      { "x-s19-play": "1", referer: "https://elsewhere.test/", host: "site.test" }, // no Sec-Fetch and a foreign referrer
      { "x-s19-play": "1" },
    ];
    for (const headers of refused) {
      expect((await ask("saree-te", headers)).status, JSON.stringify(headers)).toBe(403);
      expect((await get("saree-te", ticket, headers)).status, JSON.stringify(headers)).toBe(403);
    }
  });

  it("lets an older iPhone through (no Sec-Fetch) only with this site as the referrer", () => {
    const h = (o: Record<string, string>) => new Headers(o);
    expect(fromOurPlayer(h({ "x-s19-play": "1", referer: "http://site.test/te", host: "site.test" }))).toBe(true);
    expect(fromOurPlayer(h({ "x-s19-play": "1", referer: "https://stack19.com/", host: "x.run.app", "x-forwarded-host": "stack19.com" }))).toBe(true);
    expect(fromOurPlayer(h({ referer: "http://site.test/", host: "site.test" }))).toBe(false);
  });

  it("refuses a missing, changed, old, or other sound's ticket", async () => {
    const good = issueTicket("saree-te");
    expect((await get("saree-te", null)).status).toBe(403);
    expect((await get("saree-te", `${good.slice(0, -2)}${good.endsWith("AA") ? "BB" : "AA"}`)).status).toBe(403);
    expect((await get("saree-te", issueTicket("clinic-te"))).status).toBe(403);
    expect((await get("saree-te", issueTicket("saree-te", Date.now() - (TICKET_SECONDS + 5) * 1000))).status).toBe(403);
    const now = Date.now();
    expect(ticketGood("saree-te", issueTicket("saree-te", now), now + (TICKET_SECONDS - 2) * 1000)).toBe(true);
    expect(ticketGood("saree-te", issueTicket("saree-te", now), now + (TICKET_SECONDS + 2) * 1000)).toBe(false);
  });

  it("gives nothing for a sound that is not approved, not there, or a path; and nothing at all with the switch off", async () => {
    for (const id of ["clinic-te", "nothing-te", "../manifest", "play.seed"]) expect((await ask(id)).status, id).toBe(404);
    vi.stubEnv("SAMPLE_CALLS", "0");
    expect((await ask("saree-te")).status).toBe(404);
    expect((await get("saree-te", issueTicket("saree-te"))).status).toBe(404);
    vi.stubEnv("SAMPLE_CALLS", "1");
  });

  it("brakes one address that asks too often, not the others", async () => {
    const limit = createPlayLimiter(3, 1000);
    expect([1, 2, 3, 4].map(() => limit("a", 0))).toEqual([true, true, true, false]);
    expect(limit("b", 0)).toBe(true);
    expect(limit("a", 1000)).toBe(true);
    const flood = { ...BROWSER, "x-forwarded-for": "198.51.100.7" };
    let last = 200;
    for (let i = 0; i < 160 && last !== 429; i += 1) last = (await ask("saree-te", flood)).status;
    expect(last).toBe(429);
    expect((await ask("saree-te")).status).toBe(200);
  });

  it("signs with the image's own key when there is one, so every copy of an image agrees", () => {
    const seeded = fs.mkdtempSync(path.join(os.tmpdir(), "seed-"));
    fs.writeFileSync(path.join(seeded, "play.seed"), `${"ab".repeat(32)}\n`);
    forgetSigningKey();
    expect(signingKey(seeded).toString("hex")).toBe("ab".repeat(32));
    const t = issueTicket("saree-te");
    const k = playKey(t).toString("hex");
    forgetSigningKey();
    signingKey(seeded);
    expect(ticketGood("saree-te", t)).toBe(true);
    expect(playKey(t).toString("hex")).toBe(k);
    forgetSigningKey();
    fs.rmSync(seeded, { recursive: true, force: true });
  });

  it("answers 404 for any sound file or sound list under public/, however it is spelled", async () => {
    for (const address of ["/samples/saree-te.mp3", "/samples/manifest.json", "/samples/voices/a.mp3", "/samples/voices/manifest.json", "/audio/site/x.wav", "/samples/saree-te%2Emp3", "/Samples/x.MP3"]) {
      const res = await proxy(new NextRequest(`http://site.test${address}`));
      expect(res.status, address).toBe(404);
    }
  });
});
