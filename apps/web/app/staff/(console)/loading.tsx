import { TEXT } from "@/lib/staff/words";

/**
 * What every console screen shows while its data is on the way: the menu is already drawn by the layout, and the work area holds the shape of a page (a title bar and two cards), announced once as "Loading…". A screen with its
 * own loading.tsx keeps it. English only, like the rest of the console.
 */
export default function ConsoleLoading() {
  return (
    <div className="sc-loading" data-part="console-loading" role="status" aria-live="polite">
      <p className="sc-hint">{TEXT.loading}</p>
      <div className="sc-skel sc-skel-title" aria-hidden="true" />
      <div className="sc-card sc-skel-card" aria-hidden="true">
        <i className="sc-skel" />
        <i className="sc-skel" />
        <i className="sc-skel" />
      </div>
      <div className="sc-card sc-skel-card" aria-hidden="true">
        <i className="sc-skel" />
        <i className="sc-skel" />
      </div>
    </div>
  );
}
