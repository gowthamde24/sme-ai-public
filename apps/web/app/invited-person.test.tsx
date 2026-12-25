import { cleanup, render, screen } from "@testing-library/react";
import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeSupabase, redirectMock, redirectTarget } from "@/test/helpers";

/** An invited employee must reach /app/join, never a shop of their own (25 Dec 2026): the links on /login and /setup, and the purpose kept through sign-up, Google and the mail link. Only the closed list of lib/auth/after-sign-in.ts counts. */
const jar = new Map<string, string>();
vi.mock("next/headers", () => ({
  headers: async () => new Headers(),
  cookies: async () => ({ get: (k: string) => (jar.has(k) ? { name: k, value: jar.get(k)! } : undefined), set: (k: string, v: string) => void jar.set(k, v), delete: (k: string) => void jar.delete(k) }),
}));
vi.mock("next/navigation", () => ({ redirect: (to: string) => redirectMock(to), useRouter: () => ({ push: vi.fn(), refresh: vi.fn() }) }));
vi.mock("@/design/fonts", () => ({ v2FontClassName: () => "font-vars" }));
vi.mock("@/lib/launch/launch", () => ({ signupOpen: async () => true }));
vi.mock("@/lib/supabase/authorize-probe", () => ({ providerIsOn: async () => true }));
const signUpSent = vi.fn();
vi.mock("@/app/signup/signup-logic", () => ({ runSignUp: async (i: unknown) => (signUpSent(i), { ok: true, next: "check-email" }) }));
const supabase = vi.fn();
vi.mock("@/lib/supabase/server", () => ({ createSupabaseServerClient: async () => supabase() }));
const packs = vi.fn();
vi.mock("@/lib/api/pack", async (orig) => ({ ...(await orig<typeof import("@/lib/api/pack")>()), listPacks: () => packs(), getAuthProviders: async () => ({ google: true, facebook: false }) }));
vi.mock("@/lib/auth/session", () => ({ requireUser: async () => ({ id: "u", accessToken: "t" }) }));
vi.mock("@/lib/api/account", async (orig) => ({ ...(await orig<typeof import("@/lib/api/account")>()), fetchAccountSetup: async () => ({ state: "needed" }) }));
const signupState = vi.fn();
vi.mock("@/lib/api/signup-open", async (orig) => ({ ...(await orig<typeof import("@/lib/api/signup-open")>()), readSignupState: () => signupState() }));

import { parsePackSummary } from "@/lib/api/pack";
import { packsWire, selectableIds } from "@/lib/packs/pack-test-kit";

import { confirmLink } from "./auth/confirm/actions";
import { GET } from "./auth/callback/route";
import { signInWithGoogle } from "./login/google-action";
import LoginPage from "./login/page";
import SetupPage from "./setup/page";
import { signUp } from "./signup/actions";
import { continueWithProvider } from "./signup/oauth-actions";
import SignupPage from "./signup/page";

const q = (o: Record<string, string>) => ({ searchParams: Promise.resolve(o), params: Promise.resolve({}) }) as never;
const form = (o: Record<string, string>) => {
  const f = new FormData();
  for (const [k, v] of Object.entries(o)) f.set(k, v);
  return f;
};
/** The way back from Google, as the browser does it: it sends its cookies, and forgets one the answer deletes. */
const back = async () => {
  const res = await GET(new NextRequest("https://x.test/auth/callback?code=abc", { headers: { cookie: [...jar].map(([k, v]) => `${k}=${v}`).join("; ") } }));
  for (const c of res.cookies.getAll()) if (c.value === "") jar.delete(c.name);
  return new URL(res.headers.get("location")!);
};
const EVIL = ["https://evil.example/app/join", "//evil.example", "/app/join/../../x", "/app/join?x=1", "/app/tenants/1", ""];
const JOIN = "/app/join";

beforeEach(() => {
  jar.clear();
  vi.clearAllMocks();
  packs.mockResolvedValue(packsWire().packs.map(parsePackSummary));
  signupState.mockResolvedValue({ kind: "closed" });
  supabase.mockReturnValue({ auth: { ...fakeSupabase().auth, signInWithOAuth: async () => ({ data: { url: "https://accounts.example.test/o" }, error: null }), exchangeCodeForSession: async () => ({ error: null }) } });
});
afterEach(cleanup);

describe("an invited person", () => {
  it("/login has 'I have an invitation code'; pressed, the page says what comes next and every way in keeps the purpose", async () => {
    const { unmount } = render(await LoginPage(q({})));
    expect(screen.getByRole("link", { name: "I have an invitation code" })).toHaveAttribute("href", "/login?next=%2Fapp%2Fjoin");
    expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute("href", "/signup");
    unmount();
    render(await LoginPage(q({ next: JOIN })));
    expect(screen.queryByRole("link", { name: "I have an invitation code" })).toBeNull();
    expect(screen.getByText("After you sign in, we ask for your invitation code.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create an account" })).toHaveAttribute("href", "/signup?next=%2Fapp%2Fjoin");
    expect(document.querySelector('[data-part="google-sign-in"] input[name="next"]')).toHaveValue(JOIN);
  });
  it("/setup has the link to the page where the code is entered, on the form, before the ticks and when the state cannot be read", async () => {
    for (const s of [{ kind: "closed" }, { kind: "unreadable" }, { kind: "status", status: { open: true, consentDone: false, phoneVerified: false, phoneRequired: false, termsVersion: "1", privacyVersion: "1", aupVersion: "1", trialClaimed: false, freeStartPaise: null } }]) {
      signupState.mockResolvedValue(s);
      render(await SetupPage());
      expect(screen.getByRole("link", { name: "I have an invitation code" }), s.kind).toHaveAttribute("href", JOIN);
      cleanup();
    }
  });
  it("Google from the sign-in page comes back to the code page, once; without the purpose it goes to /app and an older one is forgotten", async () => {
    await redirectTarget(() => signInWithGoogle(form({ next: JOIN })));
    expect((await back()).pathname).toBe(JOIN);
    expect((await back()).pathname).toBe("/app");
    await redirectTarget(() => signInWithGoogle(form({ next: JOIN })));
    await redirectTarget(() => signInWithGoogle(form({ next: "/app" })));
    expect((await back()).pathname).toBe("/app");
  });
  it("sign-up keeps the purpose on both steps, and through Google and the mail link", async () => {
    const type = selectableIds()[0];
    render(await SignupPage(q({ next: JOIN, type })));
    expect(document.querySelector('#signup-provider-form input[name="next"]')).toHaveValue(JOIN);
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login?next=%2Fapp%2Fjoin");
    await redirectTarget(() => continueWithProvider(form({ provider: "google", type, next: JOIN })));
    expect((await back()).pathname).toBe(JOIN);
    await signUp({ email: "a@example.test", password: "a-long-password-1", businessType: type, acceptTerms: true, next: JOIN });
    expect(await redirectTarget(() => confirmLink(undefined, form({ type: "email", token_hash: "a".repeat(64), next: "/app" })))).toBe(JOIN);
    expect(await redirectTarget(() => confirmLink(undefined, form({ type: "email", token_hash: "a".repeat(64), next: "/app" })))).toBe("/app");
  });
  it.each(EVIL)("never follows %j: only the closed list counts, in the form and in the cookie", async (bad) => {
    await redirectTarget(() => signInWithGoogle(form({ next: bad })));
    expect((await back()).pathname).toBe("/app");
    jar.set("sme_after_sign_in", bad);
    const to = await back();
    expect(to.pathname).toBe("/app");
    expect(to.origin).not.toContain("evil");
    expect(await redirectTarget(() => confirmLink(undefined, form({ type: "email", token_hash: "a".repeat(64) })))).toBe("/app");
    render(await SignupPage(q({ next: bad, type: selectableIds()[0] })));
    expect(document.querySelector('#signup-provider-form input[name="next"]')).toBeNull();
    cleanup();
  });
});
