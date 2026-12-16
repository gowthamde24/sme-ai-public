"use server";

import { metaPixelId } from "@/lib/ads/meta-pixel-setting";
import { getFormNotice } from "@/lib/api/waitlist";
import { waitlistMode } from "@/lib/waitlist/mode";

/**
 * Whether the early-access form may offer the optional "Tell Meta that I signed up" tick (docs/contracts/ad-measurement.md, browser half, rule 1): only when the dataset id is set here (`META_PIXEL_ID`) AND the
 * running API's privacy notice says `ad_measurement: "meta"` (it says so only while it can send the event). Asked by the form when it opens; any doubt is "no".
 */
let kept: { at: number; on: boolean } | null = null;
const KEEP_MS = 60_000;

export async function adMeasurementOffer(where: "waitlist" | "signup" = "waitlist"): Promise<{ pixelId: string } | null> {
  const pixelId = metaPixelId();
  // the sign-up form offers it too (owner, 14 Dec 2026, cookie option B): there the waitlist's own switch does not matter
  if (!pixelId || (where === "waitlist" && waitlistMode() !== "on")) return null;
  // the notice is asked at most once a minute per server (every form view asks this action, and anyone can call it)
  if (!kept || Date.now() - kept.at > KEEP_MS) {
    let on = false;
    try {
      on = (await getFormNotice()).adMeasurement;
    } catch {
      on = false;
    }
    kept = { at: Date.now(), on };
  }
  return kept.on ? { pixelId } : null;
}
