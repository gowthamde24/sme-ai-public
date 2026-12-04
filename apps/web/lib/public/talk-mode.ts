import { screenMode, type ScreenMode } from "@/lib/screens/flag";
import { turnstileSiteKey } from "@/lib/security/turnstile";
import { siteMode } from "@/lib/site/mode";
import { waitlistApiBase } from "@/lib/waitlist/api-base";

/**
 * Is the "Talk to us" form on /talk-to-us, and where does it send? Its OWN switch, `TALK_FORM`, read by the SERVER at each request: `WAITLIST` (the early-access form) does not open it. Unset or anything else = off (the page says the
 * form is not open and gives WhatsApp and e-mail), in every mode. `mock` = it takes the details and keeps nothing (review and pictures). `1` = it posts to the API, and only when
 *  - `TURNSTILE_SITE_KEY` is set: with `CAPTCHA_PROVIDER=turnstile` the API's form routes check no token themselves, so without the web's check box nobody would check a sender at all; and
 *  - in website mode, `WAITLIST_API_BASE` names the production API (the address built into the image is staging's: lib/waitlist/api-base.ts).
 * Otherwise `1` means off. Pure.
 */
export function talkMode(value: string | undefined = process.env.TALK_FORM, mode = siteMode(), base: string | null = waitlistApiBase(), siteKey: string | null = turnstileSiteKey()): ScreenMode {
  const wanted = screenMode(value);
  if (wanted !== "on") return wanted;
  return siteKey === null || (mode === "website" && base === null) ? "off" : "on";
}
