"use client";

import * as React from "react";

import { say, type TodayWords } from "../today/today-words";
import { field, label } from "../visits/styles";

export type CategoryChoice = { id: string } | { name: string } | null;
const NEW = "__new__";
const NONE = "";

/**
 * "Category" in the item's form (planner, 28 Dec 2026, point 11): choose one of the shop's categories, type a new one, or none. It only says what the person chose; the form puts the item in it AFTER the item is saved (C1: saving an item never touches its category).
 * `undefined` is "not touched": nothing is sent. For every business type: the words are the shop's own.
 */
export function CategoryField({ words, categories, current, onChange, disabled = false }: { words: TodayWords; categories: readonly { id: string; name: string }[]; current: string | null; onChange: (choice: CategoryChoice | undefined) => void; disabled?: boolean }) {
  const [pick, setPick] = React.useState<string>(current ?? NONE);
  const [typed, setTyped] = React.useState("");
  const change = (value: string, text: string) => {
    if (value === NEW) onChange(text.trim() === "" ? undefined : { name: text.trim() });
    else if (value === (current ?? NONE)) onChange(undefined);
    else onChange(value === NONE ? null : { id: value });
  };
  return (
    <div data-part="category-field" className="flex max-w-md flex-col gap-1.5">
      <label htmlFor="item-category" className={label}>
        {say(words, "catalogue.cat.field")}
      </label>
      <select id="item-category" value={pick} disabled={disabled} onChange={(e) => (setPick(e.target.value), change(e.target.value, typed))} className={field}>
        <option value={NONE}>{say(words, "catalogue.cat.field.none")}</option>
        {categories.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
        <option value={NEW}>{say(words, "catalogue.cat.field.new")}</option>
      </select>
      {pick === NEW ? (
        <input aria-label={say(words, "catalogue.cat.new")} value={typed} maxLength={60} disabled={disabled} placeholder={say(words, "catalogue.cat.new")} onChange={(e) => (setTyped(e.target.value), change(NEW, e.target.value))} className={field} />
      ) : null}
    </div>
  );
}
