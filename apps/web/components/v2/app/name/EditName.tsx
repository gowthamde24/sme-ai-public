"use client";

import { Pencil } from "lucide-react";
import dynamic from "next/dynamic";
import { useRef, useState } from "react";

import { quietButton } from "@/components/v2/quiet-button";
import type { EditNameResult } from "@/lib/names/edit-name";

import type { Words } from "../words";

/** The box is a chunk of its own, loaded when somebody presses the button. */
const NameBox = dynamic(() => import("./NameBox").then((m) => m.NameBox), { ssr: false });

/**
 * "Edit name" (owner, 27 Dec 2026: the assistant sometimes hears a name wrong): the one button for it, on the lead's page, the customer's page, the chat's person panel and an opened call. It opens the box in its place; the page reads
 * itself again after saving (the server action refreshes every screen of the workspace), so the new name is on all of them. Drawn only for a role that may change it; the API decides again.
 */
export function EditName({ words, name, save }: { words: Words; name: string; save: (name: string) => Promise<EditNameResult> }) {
  const [open, setOpen] = useState(false);
  const [saved, setSaved] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const close = (done: boolean) => {
    setOpen(false);
    setSaved(done);
    requestAnimationFrame(() => button.current?.focus());
  };
  return (
    <div data-part="edit-name" className={`flex min-w-0 flex-wrap items-center gap-2 ${open ? "w-full" : ""}`}>
      {open ? (
        <NameBox words={words} name={name} save={save} close={close} />
      ) : (
        <button
          ref={button}
          type="button"
          className={quietButton}
          onClick={() => {
            setSaved(false);
            setOpen(true);
          }}
        >
          <Pencil aria-hidden="true" className="size-4 shrink-0" />
          {words["ename.open"]}
        </button>
      )}
      <span role="status" className="text-[13px] font-semibold text-muted">
        {saved && !open ? words["ename.saved"] : ""}
      </span>
    </div>
  );
}
