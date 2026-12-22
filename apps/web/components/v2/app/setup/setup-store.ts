"use client";

import { GUIDED, MAX_NAMES, NEW_LOCAL, STEP_IDS, type GuidedId, type Local, type SoldName, type StepId } from "./setup-logic";

/**
 * This device's memory of one workspace's setup (job BJ): in localStorage (try/catch), shared by the wizard, the checklist and the gate through useSyncExternalStore, and kept in memory when the browser will
 * not store it. The API holds no setup state yet, so "skipped" and "hidden" are per device (the report lists the API that would sync them); what is done is read from the API's real data every time.
 * Guided setup v1 adds the step's id (`at`: the list of steps depends on the workspace), the guided questions saved, and the names typed in "What do you sell?" until their prices are saved.
 */
const KEY = (tenantId: string) => `sme.setup.v1.${tenantId}`;
const cache = new Map<string, Local>();
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((f) => f());

const STATES = ["new", "skipped", "done", "dismissed"] as const;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
function names(v: unknown): SoldName[] {
  if (!Array.isArray(v)) return [];
  return v
    .filter((n): n is SoldName => typeof n === "object" && n !== null && typeof n.name === "string" && n.name.trim() !== "" && n.name.length <= 120 && typeof n.id === "string" && UUID.test(n.id))
    .slice(0, MAX_NAMES)
    .map((n) => ({ name: n.name, id: n.id, saved: n.saved === true }));
}
function parse(raw: string | null): Local {
  if (!raw) return NEW_LOCAL;
  try {
    const v = JSON.parse(raw) as Partial<Local>;
    return {
      state: (STATES as readonly unknown[]).includes(v.state) ? (v.state as Local["state"]) : "new",
      step: typeof v.step === "number" && Number.isInteger(v.step) && v.step >= 0 && v.step < STEP_IDS.length ? v.step : 0,
      at: (STEP_IDS as readonly unknown[]).includes(v.at) ? (v.at as StepId) : null,
      agentSeen: v.agentSeen === true,
      hoursDone: v.hoursDone === true,
      sareeDone: v.sareeDone === true,
      saved: Array.isArray(v.saved) ? GUIDED.filter((g): g is GuidedId => (v.saved as unknown[]).includes(g)) : [],
      names: names(v.names),
    };
  } catch {
    return NEW_LOCAL;
  }
}

/** The stored state of a workspace (the same object until it changes). */
export function readLocal(tenantId: string): Local {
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

export function writeLocal(tenantId: string, patch: Partial<Local>): Local {
  const next = { ...readLocal(tenantId), ...patch };
  cache.set(tenantId, next);
  try {
    window.localStorage.setItem(KEY(tenantId), JSON.stringify(next));
  } catch {
    // blocked: kept in memory until the page closes
  }
  emit();
  return next;
}

export function subscribeLocal(fn: () => void): () => void {
  listeners.add(fn);
  const onStorage = (e: StorageEvent) => {
    if (e.key && e.key.startsWith("sme.setup.v1.")) {
      cache.delete(e.key.slice("sme.setup.v1.".length)); // another tab changed it: read it again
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
export function resetSetupStore(): void {
  cache.clear();
  emit();
}
