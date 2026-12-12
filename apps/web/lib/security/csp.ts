/**
 * Content-Security-Policy for every page (ADR 0016 / T006b M3a). A fresh nonce per request: Next.js reads it from the
 * header and puts it on its own inline scripts and styles, so there is no 'unsafe-inline' for scripts and 'strict-dynamic'
 * lets those scripts load their chunks. Pages that use a nonce must render dynamically (the root layout opts in).
 *
 * Decisions, each with its reason:
 *  - connect-src 'self': the browser talks only to this app. The API and Supabase are called from the server.
 *  - style-src: nonce only in production; development adds 'unsafe-inline' (hot-reload injects un-nonced <style>).
 *  - style-src-attr 'unsafe-inline': React renders `style="..."` attributes; an attribute cannot run code. Style ELEMENTS still need the nonce.
 *  - img-src data: blob: for the authenticator QR code (an SVG data URI) and Next's image placeholders; blob: also shows the photo a person has just picked, before it is uploaded. The catalogue's photos
 *    (job BC) are signed links into the project's own Storage service, so exactly ONE more origin is allowed for images: the Supabase project's (`imageOrigin`). Never a wildcard, never for scripts,
 *    styles, frames or connections (the browser still talks only to this app).
 *  - img-src also names ONE Google address, `https://lh3.googleusercontent.com`, where the profile photo of a person who signed in with Google lives (Settings > My profile, the menu footer). Images only, one host, never a wildcard.
 *  - media-src 'self' blob: (job BF): the spoken answer of the Ask box is played from a blob: made in the page from the API's audio, never from another address. Nothing else may be played.
 *  - worker-src 'self' (job BL): the offline worker (/sw.js). With 'strict-dynamic' a host source in script-src is ignored, so the worker needs its own directive; it may only come from this site.
 *  - 'unsafe-eval' only in development (React's debugging needs it), never in production.
 *  - frame-src https://challenges.cloudflare.com only when Turnstile is on (lib/security/turnstile.ts): the check box of the public forms.
 *  - Meta's Embedded Signup ("Connect with Facebook", Customer Zero) only ON THE WHATSAPP PAGE (proxy.ts passes `facebook` for that one path): frames of www/web.facebook.com (the SDK's own frames) and connections to graph.facebook.com and those two hosts. The SDK script is
 *    added by our own nonced script ('strict-dynamic' trusts it), so script-src gets no host. Every other page is unchanged.
 *  - upgrade-insecure-requests only in production, so plain-http local development keeps working.
 */
/** Where Google keeps the profile photos of the people who sign in with Google (an image address only). */
export const GOOGLE_PHOTOS = "https://lh3.googleusercontent.com";

/** Razorpay's Checkout (owner's C9; only while RAZORPAY_CHECKOUT is on): its frame and the two addresses it talks to. The script itself is loaded by our own nonced script ('strict-dynamic'). */
export const RAZORPAY_FRAME = "https://api.razorpay.com";
export const RAZORPAY_CONNECT = "https://api.razorpay.com https://lumberjack.razorpay.com";

/**
 * Cashfree's hosted checkout (only while CASHFREE_CHECKOUT is sandbox or production): the frames of its payment page and the addresses it talks to, for that mode only.
 * Where these come from (read 27 Nov 2026): the JS SDK v3 script is https://sdk.cashfree.com/js/v3/cashfree.js and `Cashfree({ mode: "sandbox" | "production" })` picks the mode (docs: https://www.cashfree.com/docs/payments/online/web/redirect, step 2);
 * `redirectTarget: "_modal"` opens the checkout in an iframe (docs: https://www.cashfree.com/docs/payments/online/element/overview). Cashfree's docs name no CSP list, so the addresses are the ones Cashfree's own SDK file uses:
 * the checkout page frame `<api|sandbox>.cashfree.com/pg/view/sessions/checkout`, its component frames `sdk.cashfree.com/js/v3/<build>/atoms/*.html`, the SDK calls `<api|sandbox>.cashfree.com/pg/sdk/js/*` and
 * `payments(-test).cashfree.com/pgbillpayuiapi/*`. The script itself is loaded by our own nonced script ('strict-dynamic'), so script-src gets no host. Cashfree also asks the merchant to whitelist the website's domain in its dashboard before go-live
 * (https://www.cashfree.com/docs/payments/online/go-live/whitelist).
 */
export const CASHFREE_FRAME = {
  sandbox: "https://sdk.cashfree.com https://sandbox.cashfree.com https://payments-test.cashfree.com",
  production: "https://sdk.cashfree.com https://api.cashfree.com https://payments.cashfree.com",
} as const;
/** The SDK opens the checkout by submitting a FORM to Cashfree's page (observed on staging, 27 Nov 2026: "Sending form data to https://sandbox.cashfree.com/pg/view/sessions/checkout violates form-action 'self'"): its own address, and where the payment returns to, are allowed to receive a form. */
export const CASHFREE_FORM = {
  sandbox: "https://sandbox.cashfree.com https://payments-test.cashfree.com",
  production: "https://api.cashfree.com https://payments.cashfree.com",
} as const;
export const CASHFREE_CONNECT = {
  sandbox: "https://sandbox.cashfree.com https://payments-test.cashfree.com https://sdk.cashfree.com",
  production: "https://api.cashfree.com https://payments.cashfree.com https://sdk.cashfree.com",
} as const;

/**
 * Meta's pixel for the early-access form's optional ad tick (docs/contracts/ad-measurement.md, rule 6): on the PUBLIC pages only, and only when `META_PIXEL_ID` is set (proxy.ts decides). The script host is named for
 * browsers without 'strict-dynamic' (our own nonced code adds the script, which 'strict-dynamic' trusts); the beacon goes to www.facebook.com as an image or a request. The app's pages never get these.
 */
export const META_PIXEL_SCRIPT = "https://connect.facebook.net";
export const META_PIXEL_BEACON = "https://www.facebook.com";

/** Meta's Embedded Signup (only on the WhatsApp page): the frames of its SDK and the addresses the SDK talks to. */
export const FACEBOOK_FRAME = "https://www.facebook.com https://web.facebook.com";
export const FACEBOOK_CONNECT = "https://graph.facebook.com https://www.facebook.com https://web.facebook.com";

export function buildCsp(nonce: string, dev: boolean, imageOrigin: string | null = null, turnstile = false, voiceSocket: string | null = null, razorpay = false, facebook = false, cashfreeOn: false | "sandbox" | "production" = false, metaPixel = false): string {
  const directives = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}${metaPixel ? ` ${META_PIXEL_SCRIPT}` : ""}`,
    // development only: Next's hot-reload injects <style> elements without a nonce ('unsafe-inline' is ignored when a nonce is present)
    dev ? "style-src 'self' 'unsafe-inline'" : `style-src 'self' 'nonce-${nonce}'`,
    "style-src-attr 'unsafe-inline'",
    `img-src 'self' blob: data:${imageOrigin ? ` ${imageOrigin}` : ""} ${GOOGLE_PHOTOS}${metaPixel ? ` ${META_PIXEL_BEACON}` : ""}`,
    "media-src 'self' blob:",
    "worker-src 'self'",
    "font-src 'self'",
    `connect-src 'self'${dev ? " ws: wss:" : ""}${voiceSocket ? ` ${voiceSocket}` : ""}${razorpay ? ` ${RAZORPAY_CONNECT}` : ""}${cashfreeOn ? ` ${CASHFREE_CONNECT[cashfreeOn]}` : ""}${facebook ? ` ${FACEBOOK_CONNECT}` : ""}${metaPixel && !facebook ? ` ${META_PIXEL_BEACON}` : ""}`, // the API's socket address too where "Talk to your assistant" is on (BROWSER_VOICE): nothing else
    "object-src 'none'",
    "base-uri 'self'",
    `form-action 'self'${cashfreeOn ? ` ${CASHFREE_FORM[cashfreeOn]}` : ""}`,
    // the Turnstile box is a frame of Cloudflare, allowed only where the check is on (its script is loaded by our own nonced script, which 'strict-dynamic' trusts)
    ...(turnstile || razorpay || cashfreeOn || facebook ? [`frame-src${turnstile ? " https://challenges.cloudflare.com" : ""}${razorpay ? ` ${RAZORPAY_FRAME}` : ""}${cashfreeOn ? ` ${CASHFREE_FRAME[cashfreeOn]}` : ""}${facebook ? ` ${FACEBOOK_FRAME}` : ""}`] : []),
    "frame-ancestors 'none'",
    ...(dev ? [] : ["upgrade-insecure-requests"]),
  ];
  return directives.join("; ");
}

/** 128 bits from the platform's CSPRNG, base64 (the shape the Next.js guide uses). */
export function newNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let binary = "";
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary);
}

/**
 * The origin (scheme, host, port) of the Supabase project, from its public URL, or null if there is none or it is not an http(s) address. Only an origin is ever returned, so nothing from the setting
 * can add a second source, a path or a wildcard to the policy.
 */
export function storageOrigin(url: string | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "https:" || u.protocol === "http:" ? u.origin : null;
  } catch {
    return null;
  }
}

/**
 * The origin of the API's WebSocket for "Talk to your assistant" (`wss://host`), made from the API's own address and given to `connect-src` only where the feature is on (job DV: the page may open a socket to the API and to nothing else).
 * null for anything that is not a plain http(s) address.
 */
export function voiceSocketOrigin(apiBase: string | undefined): string | null {
  if (!apiBase) return null;
  try {
    const u = new URL(apiBase);
    if (u.protocol !== "https:" && u.protocol !== "http:") return null;
    return `${u.protocol === "https:" ? "wss:" : "ws:"}//${u.host}`;
  } catch {
    return null;
  }
}
