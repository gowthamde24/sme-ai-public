import { type NextRequest, NextResponse } from "next/server";

import { buildCsp, newNonce, storageOrigin, voiceSocketOrigin } from "@/lib/security/csp";
import { isMetaPopupPage } from "@/lib/security/meta-popup-pages";
import { connectReturnOf } from "@/lib/connectors/return-path";
import { isJobsOnlyPath, notFoundPathOf } from "@/lib/jobs/closed";
import { appV4, browserVoice, jobsScreens, staffConsole } from "@/lib/screens/flag";
import { PREVIEW_COOKIE, parsePreview, previewAllowed } from "@/lib/screens/preview";
import { cashfreeCheckout, razorpayCheckout } from "@/lib/plan/flag";
import { turnstileSiteKey } from "@/lib/security/turnstile";
import { isMissingPage, NOWHERE } from "@/lib/site/missing";
import { isClosedPath, websiteOnly } from "@/lib/site/mode";
import { epochMs, headerValue, inTimingScope, serverTimingOn } from "@/lib/observe/timing-format";
import { refreshSession } from "@/lib/supabase/proxy-session";
import { isSitePage } from "@/lib/site/paths";
import { hostOf, isOpsHost, opsHost, opsVerdict, plainPath } from "@/lib/staff/ops-host";
import { metaPixelId } from "@/lib/ads/meta-pixel-setting";

/**
 * Next.js 16 "proxy" (formerly middleware). Three jobs:
 *  1. give EVERY page a Content-Security-Policy with a fresh nonce (lib/security/csp.ts);
 *  2. keep the Supabase session fresh (rotates tokens, rewrites cookies);
 *  0. in website mode (SITE_MODE=website, job DQ) the app and every sign-in page answer with "Opening soon — book a demo" (the page /opening-soon), and /landing is the home page; nothing below runs;
 *  3. send signed-out visitors of /app (and of /staff, when the staff console is on) to /login, signed-in visitors of /login to /app, and a person who has an
 *     authenticator but a password-only session to the code challenge (ADR 0016).
 *
 * Jobs 2 and 3 are optimistic, NOT the security boundary. Server Components and Actions re-authenticate with
 * `requireUser()` (auth.getUser plus the assurance level), and the API re-verifies the JWT and RLS decides data access.
 */
/** Constant-time comparison of two short strings (the origin-lock secret). */
function sameSecret(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

/** A sound file, or a list of sound files, asked for under public/samples or public/audio. */
function isStaticSound(pathname: string): boolean {
  let path = pathname;
  try {
    path = decodeURIComponent(pathname);
  } catch {
    // a broken escape: judged as it came
  }
  return /^\/+(samples|audio)\/(.*\.(mp3|wav|ogg|m4a|aac|opus)|(.*\/)?manifest\.json)$/i.test(path);
}

export async function proxy(request: NextRequest) {
  const began = epochMs();
  // origin lock (job DT, docs/runbooks/origin-lock.md): when ORIGIN_LOCK_SECRET is set, only requests that came through our Cloudflare Worker (which adds it) are answered; unset = no lock
  const lock = process.env.ORIGIN_LOCK_SECRET;
  if (lock && !sameSecret(request.headers.get("x-stack19-origin") ?? "", lock)) {
    return new NextResponse("Not allowed", { status: 403, headers: { "Cache-Control": "no-store" } });
  }
  // no sound file of the website has an address (owner, 11 Dec 2026: the samples go only through /listen/{id}), also if one is ever left under public/
  if (isStaticSound(request.nextUrl.pathname)) {
    return new NextResponse(null, { status: 404, headers: { "Cache-Control": "no-store", "X-Robots-Tag": "noindex" } });
  }
  // A prefetch (Next's own, or the browser's `purpose: prefetch`) still goes through everything here except the session work. It must not skip the proxy: any caller can add that header, and what comes after the lock is
  // what closes website mode, sets the page's policy and writes the headers the pages trust (review B5, 1 Dec 2026).
  const prefetch = request.headers.has("next-router-prefetch") || request.headers.get("purpose") === "prefetch";
  // the proxy's own words for the render: whatever a caller sent under these names is thrown away
  request.headers.delete("x-sme-t0");
  // SERVER_TIMING=1 (staging only): the proxy's own time goes out as a real `Server-Timing` header on a workspace page, and the moment it took the request goes to the render (`x-sme-t0`: the proxy always sets it, a browser cannot choose it) so the render's spans can be placed on the same line. lib/observe/*
  const timing = serverTimingOn() && inTimingScope(request.nextUrl.pathname);
  if (timing) request.headers.set("x-sme-t0", String(began));
  const nonce = newNonce();
  const onWhatsappPage = isMetaPopupPage(request.nextUrl.pathname); // Meta's Embedded Signup frames and connections: only on the pages that render "Connect with Facebook" (one shared list)
  const cashfreeMode = cashfreeCheckout();
  // Meta's pixel (the early-access form's optional ad tick): allowed on the public pages only, never in the app, staff, sign-in or setup pages
  const pixelPage = metaPixelId() !== null && !/^\/(app|staff|login|auth|signup|setup|connect|integrations)(\/|$)/.test(request.nextUrl.pathname);
  const csp = buildCsp(nonce, process.env.NODE_ENV === "development", storageOrigin(process.env.NEXT_PUBLIC_SUPABASE_URL), turnstileSiteKey() !== null, browserVoice() || appV4() ? voiceSocketOrigin(process.env.NEXT_PUBLIC_API_BASE_URL) : null, razorpayCheckout(), onWhatsappPage, cashfreeMode === "off" ? false : cashfreeMode, pixelPage); // the API's socket: "Talk to your assistant" (BROWSER_VOICE) and, in app v4, taking over a live call
  // Next.js reads the nonce from the REQUEST's policy header while it renders.
  request.headers.set("x-nonce", nonce);
  request.headers.set("Content-Security-Policy", csp);

  const { pathname, search } = request.nextUrl;
  // where the person is, for requireUser(): a signed-out redirect from deep in a page can then carry ?next= (job BW). Always set here, so a caller cannot choose it.
  request.headers.set("x-sme-path", pathname + search);
  // an advert's link can name the page's language (`?lang=te`, owner 12 Dec 2026): the home page and the fixed site pages go to that language's address, every other part of the address kept (nothing is stored)
  const adLang = request.nextUrl.searchParams.get("lang");
  if (adLang && (adLang === "te" || adLang === "hi" || adLang === "kn" || adLang === "ta" || adLang === "en") && (pathname === "/" || isSitePage(pathname.slice(1))) && !isOpsHost(hostOf(request.headers))) {
    const to = new URL(adLang === "en" ? pathname : `/${adLang}${pathname === "/" ? "" : pathname}`, request.url);
    request.nextUrl.searchParams.forEach((v, k) => {
      if (k !== "lang") to.searchParams.append(k, v);
    });
    return NextResponse.redirect(to, 307);
  }
  if (websiteOnly()) {
    const closed = isClosedPath(pathname) ? NextResponse.rewrite(new URL("/opening-soon", request.url), { request }) : pathname === "/landing" ? NextResponse.redirect(new URL("/", request.url), 308) : null;
    if (closed) {
      closed.headers.set("Content-Security-Policy", csp);
      return closed;
    }
    // a wrong address gets the site's 404 drawn on the server (lib/site/missing.ts), not an empty page for the script to fill
    if (isMissingPage(pathname)) {
      const gone = NextResponse.rewrite(new URL(NOWHERE, request.url), { request, status: 404 });
      gone.headers.set("Content-Security-Policy", csp);
      return gone;
    }
  }
  // ops.stack19.com serves only the staff console, and /staff answers only there (OPS_HOST, lib/staff/ops-host.ts; unset = nothing changes)
  const ops = opsVerdict(hostOf(request.headers), plainPath(pathname), opsHost());
  if (ops === "to-console") return NextResponse.redirect(new URL("/staff", request.url), 307);
  if (ops === "missing") return new NextResponse("Not found", { status: 404, headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store", "X-Robots-Tag": "noindex", "Content-Security-Policy": csp } });
  // the staff console (STAFF_CONSOLE, owner 13 Nov 2026): /staff and below need a signed-in session like /app; with the flag off the area is a plain 404 (no sign-in redirect that would show it exists)
  const staffPath = plainPath(pathname); // an encoded /staff (/%73taff) is still the staff area
  const staffArea = (staffPath === "/staff" || staffPath.startsWith("/staff/")) && staffConsole() !== "off";
  // /app and below, never a file that merely starts with the letters (launch walk, 19 Dec 2026: /apple-touch-icon.png, the icon an iPhone fetches for the home screen, was sent to /login)
  const appArea = pathname === "/app" || pathname.startsWith("/app/");
  const connectDone = pathname === "/connect/done"; // the small page a sign-in at another tool comes back to (below): the person must be signed in, like in /app
  const needsSession =
    appArea ||
    connectDone ||
    staffArea ||
    pathname === "/login" ||
    pathname.startsWith("/auth/") ||
    pathname === "/integrations/meta-leads/return"; // Facebook's way back: the session is refreshed here, the route itself decides (it must keep what came with it)

  if (!needsSession || prefetch) {
    // no session work for a prefetch (as before): the page and its actions check the person themselves (requireUser)
    const response = NextResponse.next({ request });
    response.headers.set("Content-Security-Policy", csp);
    return response;
  }

  const sessionFrom = epochMs();
  const { response, user, needsSecondFactor } = await refreshSession(request);
  const sessionMs = epochMs() - sessionFrom;

  if (!user && (appArea || connectDone || staffArea)) {
    const login = new URL("/login", request.url);
    login.searchParams.set("next", pathname + search);
    return redirectWithCookies(login, response, csp);
  }
  if (user && pathname === "/login") {
    return redirectWithCookies(new URL("/app", request.url), response, csp);
  }
  if (user && needsSecondFactor && (appArea || connectDone || staffArea)) {
    const challenge = new URL("/auth/mfa", request.url);
    challenge.searchParams.set("next", pathname + search);
    return redirectWithCookies(challenge, response, csp);
  }
  response.headers.set("Content-Security-Policy", csp);
  // a sign-in at another tool (Zoho, Salesforce, HubSpot, Pipedrive, Google Calendar) coming back to the Connectors or Calendar page: the SMALL standalone page /connect/done answers instead of the app frame (owner, 5 Dec 2026). A rewrite: the address
  // in the browser stays the one the provider's callback sent, so the API needs no change; the standalone page is built only from the known words (lib/connectors/return-path.ts). The address holds a one-time ticket: no Referer leaves it.
  const back = user ? connectReturnOf(pathname, request.nextUrl.searchParams) : null;
  if (back) {
    const target = new URL("/connect/done", request.url);
    target.search = back.query.toString();
    const small = NextResponse.rewrite(target, { request });
    for (const cookie of response.cookies.getAll()) small.cookies.set(cookie);
    small.headers.set("Content-Security-Policy", csp);
    small.headers.set("Cache-Control", "no-store");
    small.headers.set("Referrer-Policy", "no-referrer");
    return small;
  }
  // JOBS off: the Jobs pages and What you sell answer a TRUE 404 here, before any page renders (they have a loading screen, so a notFound() inside them would already be sent as 200). One browser that is previewing (staging, lib/screens/preview.ts) is let through.
  const previewing = previewAllowed() && parsePreview(request.cookies.get(PREVIEW_COOKIE)?.value) !== null;
  if (user && isJobsOnlyPath(pathname) && jobsScreens() === "off" && !previewing) {
    const gone = NextResponse.rewrite(new URL(notFoundPathOf(pathname), request.url), { request, status: 404 });
    for (const cookie of response.cookies.getAll()) gone.cookies.set(cookie);
    gone.headers.set("Content-Security-Policy", csp);
    gone.headers.set("Cache-Control", "no-store");
    return gone;
  }
  // the page where an invitation code is entered (job CC): nothing of its address may leave in a Referer header
  if (pathname === "/app/join") response.headers.set("Referrer-Policy", "no-referrer");
  if (timing) response.headers.set("Server-Timing", headerValue([["proxy_pre", sessionFrom - began], ["proxy_session", sessionMs], ["proxy_total", epochMs() - began]]));
  return response;
}

/** A redirect must carry any cookies the session refresh just set (or cleared). */
function redirectWithCookies(target: URL, from: NextResponse, csp: string) {
  const redirect = NextResponse.redirect(target);
  for (const cookie of from.cookies.getAll()) redirect.cookies.set(cookie);
  from.headers.forEach((value, key) => {
    if (key === "cache-control" || key === "expires" || key === "pragma") {
      redirect.headers.set(key, value);
    }
  });
  redirect.headers.set("Content-Security-Policy", csp);
  return redirect;
}

// Every page, prefetches included (see `prefetch` above), but not static assets. There is no route under /api in this app.
export const config = {
  matcher: [
    {
      source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
    },
  ],
};
