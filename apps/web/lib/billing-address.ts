import type { BillingAddress } from "@/lib/api/gstin";
import { isGstStateCode } from "@/lib/gst-states";

/** The checks of Business billing details, the same as the API's (docs/contracts/invoice-and-receipt.md): used in the form and again in the server action. An empty field is "clear it". */
export type AddressField = "legalName" | "address" | "city" | "stateCode" | "pin";
export function readBillingAddress(input: unknown): { ok: true; value: BillingAddress } | { ok: false; field: AddressField } {
  const raw = typeof input === "object" && input !== null ? (input as Record<string, unknown>) : {};
  const text = (k: AddressField): string => (typeof raw[k] === "string" ? (raw[k] as string).replace(/\r\n?/g, "\n").trim() : "");
  const legalName = text("legalName").replace(/\s+/g, " ");
  const address = text("address");
  const city = text("city").replace(/\s+/g, " ");
  const stateCode = text("stateCode");
  const pin = text("pin").replace(/\s/g, "");
  if (legalName.length > 200) return { ok: false, field: "legalName" };
  if (address !== "" && (address.length < 5 || address.length > 300)) return { ok: false, field: "address" };
  if (city !== "" && (city.length < 2 || city.length > 80)) return { ok: false, field: "city" };
  if (stateCode !== "" && !isGstStateCode(stateCode)) return { ok: false, field: "stateCode" };
  if (pin !== "" && !/^[1-9][0-9]{5}$/.test(pin)) return { ok: false, field: "pin" };
  return { ok: true, value: { legalName: legalName || null, address: address || null, city: city || null, stateCode: stateCode || null, pin: pin || null } };
}
