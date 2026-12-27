/** A system id and not a name: a UUID, a long hex run, or "Lead 3f2a9b1c" / "contact_3f2a9b1c" (what an intake that had no name may have stored). */
export function looksLikeId(text: string): boolean {
  const t = text.trim();
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(t) || /^(?=.*\d)[0-9a-f]{8,}$/i.test(t) || /^(?:new[\s_-]*)?(?:whatsapp[\s_-]*customer|whatsapp|customer|lead|contact|enquiry|inquiry|cnt|usr|user)[\s#:_-]*(?=[0-9a-f-]*\d)[0-9a-f-]{6,}$/i.test(t);
}
