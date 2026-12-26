import words from "./dev-guide.json";
import { DEV_GUIDE_SLUG, type IndustryLang } from "./industries";

/**
 * The public developer guide "Send us a lead, get the call" (`/for/developers`, and `/te|hi|kn/for/developers`; served with the industry pages, flag INDUSTRY_PAGES). One page, the words in four languages (dev-guide.json), the code
 * language-neutral and here. Every fact is from docs/contracts/developer-api.md (test mode): the address is the one shown in the workspace, the key is never given, the examples carry placeholders only. Nothing here says live keys, real
 * calls or a feature that is not on: developer access is "set up with you" (the words "in early access" went on 26 Dec 2026 with the launch). DRAFT (26 Dec 2026): that sentence in te, hi and kn is a draft the owner approved unread, not a native read; this file has no per-line status marker.
 */

export { DEV_GUIDE_SLUG };

export type DevGuideSection = { id: "how" | "address" | "send" | "answer" | "events" | "limits"; title: string; text: string; /** said as a numbered list under the heading, in place of `text` */ steps?: readonly string[] };
export type DevGuide = {
  label: string;
  headline: string;
  sub: string;
  metaTitle: string;
  metaDescription: string;
  cta: string;
  requestLabel: string;
  verifyLabel: string;
  sections: readonly DevGuideSection[];
};

const WORDS = words as unknown as Record<IndustryLang, DevGuide>;
export const devGuideIn = (lang: IndustryLang): DevGuide => WORDS[lang];

/** The request of the example: placeholders for the address and the key, a made-up person, a made-up number (its last digit 1 = "interested" in test mode). */
export const SEND_EXAMPLE = `curl -s -X POST "$BASE_URL/api/v1/leads" \\
  -H "Authorization: Bearer $API_KEY" \\
  -H "Idempotency-Key: $UNIQUE_ID" \\
  -H "Content-Type: application/json" \\
  -d '{"name":"Ravi Kumar","phone":"+919800000001","source":"website","consent":{"given":true,"text":"I agree to be called about my enquiry."}}'`;

/** The check of an event's signature (docs/contracts/developer-api.md section 4): HMAC-SHA256 of "<t>.<raw body>" with the endpoint's secret, a constant-time compare, nothing older than 5 minutes. */
export const VERIFY_EXAMPLE = `import crypto from "node:crypto";

// rawBody: the body exactly as it arrived (a string). header: the Stack19-Signature header. secret: your endpoint's secret.
export function isFromStack19(rawBody, header, secret) {
  const parts = Object.fromEntries(header.split(",").map((p) => p.split("=")));
  if (!parts.t || !parts.v1) return false;
  if (Math.abs(Date.now() / 1000 - Number(parts.t)) > 300) return false; // older than 5 minutes
  const want = crypto.createHmac("sha256", secret).update(\`\${parts.t}.\${rawBody}\`).digest("hex");
  const a = Buffer.from(want);
  const b = Buffer.from(parts.v1);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}`;
