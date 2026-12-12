"use server";

import { metaPixelId } from "@/lib/ads/meta-pixel-setting";
import { getFormNotice } from "@/lib/api/waitlist";
import { waitlistMode } from "@/lib/waitlist/mode";

/**
 * Whether the early-access form may offer the optional "Tell Meta that I signed up" tick (docs/contracts/ad-measurement.md, browser half, rule 1): only when the dataset id is set here (`META_PIXEL_ID`) AND the
 * running API's privacy notice says `ad_measurement: "meta"` (it says so only while it can send the event). Asked by the form when it opens; any doubt is "no".
 */
export async function adMeasurementOffer(): Promise<{ pixelId: string } | null> {
  const pixelId = metaPixelId();
  if (!pixelId || waitlistMode() !== "on") return null;
  try {
    return (await getFormNotice()).adMeasurement ? { pixelId } : null;
  } catch {
    return null;
  }
}
