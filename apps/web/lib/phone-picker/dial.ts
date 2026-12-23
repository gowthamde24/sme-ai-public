/** The forwarding code as a link the phone's own dialler opens (owner, 23 Dec 2026: "Dial this code"): `#` must be written %23 in a tel: address, or everything after it is lost. Nothing is dialled by us. */
export const dialHref = (code: string): string => `tel:${code.replaceAll("#", "%23")}`;
