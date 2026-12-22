"use client";

import { GUIDED, MAX_NAMES, NEW_GUIDED, STEP_IDS, type GuidedId, type GuidedLocal, type SoldName, type StepId } from "./guided-steps";

/**
 * This device's memory of the guided questions of one workspace (guided setup v1): the step, the questions saved, the names typed in "What do you sell?" until their prices are saved. Its own localStorage key, beside
 * the first-run setup's (setup-store.ts, which Today loads with every page): this one loads only with the wizard and /setup. Shared through useSyncExternalStore; kept in memory when the browser will not store it.
 */
const KEY = (tenantId: string) => `sme.setup.gs.v1.${tenantId}`;
const cache = new Map<string, GuidedLocal>();
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((f) => f());
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

function names(v: unknown): SoldName[] {
  if (!Array.isArray(v)) return [];
  return v
    .filter((n): n is SoldName => typeof n === "object" && n !== null && typeof n.name === "string" && n.name.trim() !== "" && n.name.length <= 120 && typeof n.id === "string" && UUID.test(n.id))
    .slice(0, MAX_NAMES)
    .map((n) => ({ name: n.name, id: n.id, saved: n.saved === true }));
}
function parse(raw: string | null): GuidedLocal {
  if (!raw) return NEW_GUIDED;
  try {
    const v = JSON.parse(raw) as Partial<GuidedLocal>;
    return {
      at: (STEP_IDS as readonly unknown[]).includes(v.at) ? (v.at as StepId) : null,
      saved: Array.isArray(v.saved) ? GUIDED.filter((g): g is GuidedId => (v.saved as unknown[]).includes(g)) : [],
      names: names(v.names),
    };
  } catch {
    return NEW_GUIDED;
  }
}

export function readGuided(tenantId: string): GuidedLocal {
  const known = cache.get(tenantId);
  if (known) return known;
  let raw: string | null = null;
  try {
    raw = window.localStorage.getItem(KEY(tenantId));
  } catch {
    // storage is blocked: the memory below holds it for this page
  }
  const local = parse(raw);
  cache.set(tenantId, local);
  return local;
}

export function writeGuided(tenantId: string, patch: Partial<GuidedLocal>): GuidedLocal {
  const next = { ...readGuided(tenantId), ...patch };
  cache.set(tenantId, next);
  try {
    window.localStorage.setItem(KEY(tenantId), JSON.stringify(next));
  } catch {
    // blocked: kept in memory until the page closes
  }
  emit();
  return next;
}

export function subscribeGuided(fn: () => void): () => void {
  listeners.add(fn);
  const onStorage = (e: StorageEvent) => {
    if (e.key && e.key.startsWith("sme.setup.gs.v1.")) {
      cache.delete(e.key.slice("sme.setup.gs.v1.".length));
      fn();
    }
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(fn);
    window.removeEventListener("storage", onStorage);
  };
}

/** For tests. */
export function resetGuidedStore(): void {
  cache.clear();
  emit();
}
