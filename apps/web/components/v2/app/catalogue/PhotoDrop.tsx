"use client";

import * as React from "react";

/** True when what is being dragged holds files (text or a link dragged from the page is left alone). */
export const holdsFiles = (types: readonly string[] | DOMStringList | null | undefined): boolean => Array.from(types ?? []).includes("Files");

/**
 * The photo section of an item form, as a place to DROP photos too (owner, 22 Dec 2026: "upload button AND drag and drop").
 * A drop goes to the form's own `onFiles` (the same path as "Choose photos": the same limits, shrinking, type check and upload), so nothing new can go wrong there.
 * While files are dragged over it, the section shows a dashed border; there is no hint text (no new words before launch). It is not a control: the keyboard and a
 * screen reader keep using the "Take a photo" / "Choose photos" buttons, and a phone (no dragging) keeps the camera and its normal photo picker.
 * While the form is open, files dropped anywhere else on the page are caught, so the browser does not open the photo in place of the form (and lose what was typed).
 */
export function PhotoDrop({ labelledBy, disabled, onFiles, children }: { labelledBy: string; disabled: boolean; onFiles: (files: FileList) => void; children: React.ReactNode }) {
  const [over, setOver] = React.useState(false);
  const depth = React.useRef(0);
  React.useEffect(() => {
    const stray = (e: DragEvent) => {
      if (holdsFiles(e.dataTransfer?.types)) e.preventDefault();
    };
    window.addEventListener("dragover", stray);
    window.addEventListener("drop", stray);
    return () => {
      window.removeEventListener("dragover", stray);
      window.removeEventListener("drop", stray);
    };
  }, []);
  return (
    <section
      aria-labelledby={labelledBy}
      data-drop="photos"
      data-over={over ? "true" : undefined}
      onDragEnter={(e) => {
        if (disabled || !holdsFiles(e.dataTransfer.types)) return;
        e.preventDefault();
        depth.current += 1;
        setOver(true);
      }}
      onDragOver={(e) => {
        if (disabled || !holdsFiles(e.dataTransfer.types)) return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
      }}
      onDragLeave={(e) => {
        if (!holdsFiles(e.dataTransfer.types)) return;
        depth.current = Math.max(0, depth.current - 1);
        if (depth.current === 0) setOver(false);
      }}
      onDrop={(e) => {
        if (!holdsFiles(e.dataTransfer.types)) return;
        e.preventDefault();
        depth.current = 0;
        setOver(false);
        if (!disabled && e.dataTransfer.files.length > 0) onFiles(e.dataTransfer.files);
      }}
      className={`-m-2 flex flex-col gap-3 rounded-xl border-2 border-dashed p-2 ${over ? "border-brand-edge bg-brand-bg" : "border-transparent"}`}
    >
      {children}
    </section>
  );
}
