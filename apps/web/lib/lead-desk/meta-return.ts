/** The ways back from Facebook that did not connect (C1's docs/contracts/meta-lead-ads.md, screen 3): `?meta=` on Lead sources. */
export const META_RETURNS = ["denied", "missing_permission", "expired", "error"] as const;
export type MetaReturn = (typeof META_RETURNS)[number];
