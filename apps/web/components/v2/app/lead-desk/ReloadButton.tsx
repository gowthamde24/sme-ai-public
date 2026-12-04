"use client";

import { btnQuiet } from "../ui";

/** "Reload the page": for a save the server did not confirm (it may have been saved), so a person looks at the page as it is now before trying again. */
export function ReloadButton({ label }: { label: string }) {
  const reload = () => window.location.reload();
  return (
    <button type="button" data-part="reload" onClick={reload} className={`${btnQuiet} mt-2`}>
      {label}
    </button>
  );
}
