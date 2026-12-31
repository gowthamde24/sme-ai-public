/**
 * WHO a saved message goes to, read from the campaign's own saved audience (`campaigns.audience_filter`, written by the database function that adds the guardians: `{ scope: "all" | "programme" | "group", programme_id?, group_id?, date }`), never from a browser and never from the campaign's name. `programme` = a class, `group` = a section of it. Pure.
 * "unknown" = nothing saved, a scope we do not know, or an id that is not in the school's class list any more (a deleted class): the page then says so and the Send button waits.
 * A fee reminder has the ledger's own filter with other keys: it is handled by the caller, not here.
 */
export type ClassList = readonly { id: string; name: string; groups: readonly { id: string; label: string }[] }[];
export type To = { kind: "all" } | { kind: "class"; name: string; programmeId: string; groupId?: string } | { kind: "unknown" };

export function audienceTo(filter: Record<string, unknown> | null | undefined, classes: ClassList): To {
  if (!filter || typeof filter !== "object") return { kind: "unknown" };
  const scope = filter.scope;
  if (scope === "all") return { kind: "all" };
  if (scope === "programme") {
    const c = typeof filter.programme_id === "string" ? classes.find((p) => p.id === filter.programme_id) : undefined;
    return c ? { kind: "class", name: c.name, programmeId: c.id } : { kind: "unknown" };
  }
  if (scope === "group") {
    const id = filter.group_id;
    if (typeof id !== "string") return { kind: "unknown" };
    for (const p of classes) {
      const g = p.groups.find((x) => x.id === id);
      if (g) return { kind: "class", name: `${p.name} ${g.label}`, programmeId: p.id, groupId: g.id };
    }
  }
  return { kind: "unknown" };
}
