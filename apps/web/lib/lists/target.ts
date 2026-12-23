import type { ImportTarget } from "@/components/v2/app/sell/types";

import type { SellList } from "./types";

/** What an import needs to know of a list: its default price column, its count column and, when it has one, its Category column with the owner's words. */
export function targetOf(l: SellList): ImportTarget {
  const by = (role: string) => l.columns.find((c) => c.role === role);
  const category = by("category");
  const priceKey = (l.columns.find((c) => c.role === "price" && c.quoteDefault) ?? by("price"))?.key ?? null;
  return { id: l.id, name: l.name, priceKey, priceLabel: priceKey === null ? null : l.columns.find((c) => c.key === priceKey)?.label ?? null, otherPrices: l.columns.flatMap((c) => (c.type === "rupees" && c.key !== null && c.key !== priceKey ? [{ key: c.key, label: c.label }] : [])), quantityKey: l.columns.find((c) => c.role === "quantity" && c.type === "number")?.key ?? null, categoryKey: category?.key ?? null, categoryChoices: category?.choices ?? [] };
}
