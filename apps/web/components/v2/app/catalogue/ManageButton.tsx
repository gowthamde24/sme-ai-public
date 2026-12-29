"use client";

import * as React from "react";

import type { Categories } from "@/lib/api/categories";

import type { CategoryActions } from "./ManageCategories";

type Part = typeof import("./ManageCategories");
const loadPart = (): Promise<Part> => import("./ManageCategories");

/** The button of "Edit categories" / "Add a category": the window itself is loaded on the first press (the catalogue route's first-visit JavaScript has a budget); it says it is loading and a failed load says so. */
export function ManageButton({ label, loading, failed, words, categories, actions, buttonClass, load = loadPart }: { /** for tests: how the window is loaded */ load?: () => Promise<Part>; /** the look of the button, handed down by the server (this file imports no shared style: a shared module in a first-load file moves chunks) */ buttonClass: string; label: string; loading: string; failed: string; words: Record<string, string>; categories: Categories; actions: CategoryActions }) {
  const [part, setPart] = React.useState<Part | "loading" | "failed" | null>(null);
  const [open, setOpen] = React.useState(false);
  const Window = typeof part === "object" ? part?.ManageCategories : null;
  return (
    <>
      <button type="button" disabled={part === "loading"} className={`${buttonClass} shrink-0`} data-part="cat-manage" onClick={() => (Window ? setOpen(true) : (setPart("loading"), load().then((m) => (setPart(m), setOpen(true)), () => setPart("failed"))))}>
        {part === "loading" ? loading : label}
      </button>
      {part === "failed" ? <span role="alert" className="text-sm text-red-text">{failed}</span> : null}
      {open && Window ? <Window words={words} initial={categories} actions={actions} onClose={() => setOpen(false)} /> : null}
    </>
  );
}
