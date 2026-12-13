/** The Meta dataset (pixel) id for the early-access form (run setting `META_PIXEL_ID`, digits only); null = ad measurement is not offered at all. */
export function metaPixelId(): string | null {
  const v = process.env.META_PIXEL_ID?.trim();
  return v && /^[0-9]{6,20}$/.test(v) ? v : null;
}
