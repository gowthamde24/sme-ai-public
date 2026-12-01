import { apiPublicRequest } from "@/lib/api/client";

/**
 * Cloudflare Turnstile on the public forms (the waitlist, the contact form and the sign-in after failures): a privacy-friendly check that a person, not a script, is sending the form. SERVER ONLY.
 * The web holds NO secret (a test of the hosting list keeps it so): the site key is public and is the only setting here (`TURNSTILE_SITE_KEY`); the token is checked by the API (`POST /v1/public/turnstile/verify`, C1: it holds the
 * Cloudflare secret and asks Cloudflare). The check is ON when the site key is set; set it only after the API has the endpoint. When on, a form without a good token is refused: no token, a bad one, a used one, or a check that cannot be
 * reached all mean "not checked" (it fails closed). With no site key the forms work as they always did (local work, tests, a deploy before the owner has made the Cloudflare widget). The token is single use: the browser asks for a fresh one after every try.
 * WHERE THE TOKEN GOES (contract-dpdp.md, "form_check"): a token is spent in ONE place. A form the API stores (waitlist, "Talk to us") sends it with its own post when `GET /v1/privacy/notice` says `form_check: "in_form"` (formProof, below):
 * the API then checks it, and a post straight to the API is checked too. With an API that says nothing, the token is spent here first and the form carries `null`, as before. The sign-in and the contact page's WhatsApp hand-off use passesTurnstile.
 */
const MAX_TOKEN = 2048;

export type Verify = (token: string, ip: string | null) => Promise<boolean>;

/** The API's answer: `{ ok: true }` for a person. Anything else (an error, another shape) is "no". */
const viaApi: Verify = async (token, ip) => {
  try {
    const out = await apiPublicRequest("/v1/public/turnstile/verify", { method: "POST", body: { token, ...(ip ? { ip } : {}) } });
    return typeof out === "object" && out !== null && (out as { ok?: unknown }).ok === true;
  } catch {
    return false;
  }
};

/** The public site key if the check is on, else null. */
export function turnstileSiteKey(key: string | undefined = process.env.TURNSTILE_SITE_KEY): string | null {
  return key?.trim() || null;
}

const looksLikeToken = (token: unknown): token is string => typeof token === "string" && token.length >= 10 && token.length <= MAX_TOKEN;

/** Can a form be taken at all: the check is off, or the box gave something that can be a token? Asks nobody. */
export function hasFormToken(token: unknown, siteKey: string | undefined = process.env.TURNSTILE_SITE_KEY): boolean {
  return turnstileSiteKey(siteKey) === null || looksLikeToken(token);
}

/**
 * What a form's own post carries as `captcha_token`, or null when the form must not be sent. `inForm` = the API checks the token on the form's route: it goes there UNSPENT. Otherwise (an older API) it is spent at the verify route here and the form carries null.
 * With the web's check off the form carries null; an API that checks then refuses it (`captcha_failed`): closed, never unchecked.
 */
export async function formProof(token: unknown, ip: string | null, inForm: boolean, siteKey: string | undefined = process.env.TURNSTILE_SITE_KEY, verify: Verify = viaApi): Promise<{ captchaToken: string | null } | null> {
  if (turnstileSiteKey(siteKey) === null) return { captchaToken: null };
  if (!looksLikeToken(token)) return null;
  if (inForm) return { captchaToken: token };
  return (await verify(token, ip)) ? { captchaToken: null } : null;
}

/** Did this token come from a person? True when the check is off. `siteKey` and `verify` are for tests. */
export async function passesTurnstile(token: unknown, ip: string | null, siteKey: string | undefined = process.env.TURNSTILE_SITE_KEY, verify: Verify = viaApi): Promise<boolean> {
  if (turnstileSiteKey(siteKey) === null) return true;
  if (!looksLikeToken(token)) return false;
  return verify(token, ip);
}
