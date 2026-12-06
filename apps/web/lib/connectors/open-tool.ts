import type { Card, ConnectorsPage } from "@/lib/api/crm-push";

/**
 * `?tool=<type>` on the Connect page opens that tool's card in the side panel (owner, 6 Dec 2026). Only a word of the closed shape that names a card the API gave, and only one that is open for the shop to use (a tool we have not registered with has no card to open),
 * counts: anything else (a made-up word, a tool the API does not have, a tool that needs setup by us) is simply no panel.
 */
export function cardToOpen(tool: string | undefined, results: ConnectorsPage | null): Card | null {
  if (!tool || !/^[a-z0-9_]{2,30}$/.test(tool) || !results) return null;
  return results.items.find((c) => c.type === tool && c.state !== "needs_setup") ?? null;
}
