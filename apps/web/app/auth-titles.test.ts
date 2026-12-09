import { afterEach, describe, expect, it, vi } from "vitest";

const jar: Record<string, string> = {};
vi.mock("next/headers", () => ({ cookies: async () => ({ get: (k: string) => (k in jar ? { value: jar[k] } : undefined) }), headers: async () => new Headers() }));
vi.mock("next/navigation", () => ({ redirect: (to: string) => { throw new Error(`redirect ${to}`); }, notFound: () => { throw new Error("not found"); } }));
vi.mock("@/lib/auth/session", () => ({ requireUser: vi.fn(), requireUserBeforeSecondFactor: vi.fn() }));

import { generateMetadata as forgot } from "./auth/forgot/page";
import { generateMetadata as login } from "./login/page";
import { generateMetadata as signup } from "./signup/page";
import { generateMetadata as checkEmail } from "./signup/check-email/page";

afterEach(() => {
  for (const k of Object.keys(jar)) delete jar[k];
});

const PAGES = { login, forgot, signup, checkEmail } as const;
const ENGLISH = { login: "Sign in · Stack19", forgot: "Reset your password · Stack19", signup: "Create your account · Stack19", checkEmail: "Check your email · Stack19" } as const;

describe("the browser tab of the sign-in and sign-up pages (9 Dec 2026)", () => {
  it("is English as before when the language is English, not chosen, or Tamil", async () => {
    for (const [name, page] of Object.entries(PAGES)) {
      expect((await page()).title, name).toBe(ENGLISH[name as keyof typeof ENGLISH]);
      jar.sme_lang = "ta";
      expect((await page()).title, `${name} ta`).toBe(ENGLISH[name as keyof typeof ENGLISH]);
      delete jar.sme_lang;
    }
  });
  it.each([["te", /[ఀ-౿]/], ["hi", /[ऀ-ॿ]/], ["kn", /[ಀ-೿]/]] as const)("%s: says the page's own heading in that language, with the product name", async (lang, script) => {
    jar.sme_lang = lang;
    for (const [name, page] of Object.entries(PAGES)) {
      const title = String((await page()).title);
      expect(title, name).toMatch(script);
      expect(title, name).toMatch(/ · Stack19$/);
    }
  });
});
