"use client";

import { useEffect, useRef, useState } from "react";

import { loadPixel, newEventId, revokePixel, trackLead } from "@/lib/ads/meta-pixel";
import { SIGNUP_AD_COOKIE, SIGNUP_AD_DAYS, writeSignupAd } from "@/lib/ads/signup-ad";

/**
 * The optional, UNTICKED "Tell Meta that I signed up" box on sign-up step 2 (owner, 14 Dec 2026: Meta tracking at launch; cookie option B). Nothing before the tick: no Meta script, no cookie. Ticked: Meta's pixel loads
 * (no form data, lib/ads/meta-pixel.ts), one event id is kept with the page address in a first-party cookie for 7 days, and the next sign-up press (the e-mail form or a Google/Facebook button) sends the pixel's
 * Lead once with that id; the first-login set-up sends the same id to the API (lib/ads/signup-ad-send.ts), so Meta counts them as one. Unticked again: the pixel stops and the cookie goes.
 */
export function SignupAdTick({ pixelId, label }: { pixelId: string; label: string }) {
  const [on, setOn] = useState(false);
  const event = useRef<string | null>(null);
  const sent = useRef(false);
  useEffect(() => {
    if (!on) return;
    // any sign-up press on the page (the e-mail form, Google, Facebook) sends the one Lead
    const onSubmit = () => {
      if (sent.current || !event.current) return;
      sent.current = true;
      trackLead(event.current);
    };
    document.addEventListener("submit", onSubmit, true);
    return () => document.removeEventListener("submit", onSubmit, true);
  }, [on]);
  const change = (next: boolean) => {
    setOn(next);
    const secure = window.location.protocol === "https:" ? "; Secure" : "";
    if (next) {
      event.current ??= newEventId();
      loadPixel(pixelId);
      document.cookie = `${SIGNUP_AD_COOKIE}=${writeSignupAd({ eventId: event.current, pageUrl: window.location.href })}; Max-Age=${SIGNUP_AD_DAYS * 86400}; Path=/; SameSite=Lax${secure}`;
    } else {
      revokePixel();
      document.cookie = `${SIGNUP_AD_COOKIE}=; Max-Age=0; Path=/; SameSite=Lax${secure}`;
    }
  };
  return (
    <label className="flex items-start gap-3 text-sm" data-part="signup-ad-tick">
      <input type="checkbox" checked={on} onChange={(e) => change(e.target.checked)} className="mt-0.5 size-6 shrink-0 accent-brand-text" />
      <span>{label}</span>
    </label>
  );
}
