/** The two things the home page's islands say to each other, in a module of their own so that listening costs no island's code. */

/** A sample started: every other player stops (one voice at a time). */
export const PLAYING_EVENT = "s19:playing";
/** A business tile was tapped: the early-access form is pre-filled with it. */
export const BIZ_EVENT = "s19:business";

export type BizChoice = { value: string; label: string };
let lastBiz: BizChoice | null = null;
/** Says which business was chosen (a tap, or an advert's `?biz=`), and remembers it for a listener that starts later (the sign-up sheet's chunk may arrive after the picker's). */
export function announceBiz(choice: BizChoice): void {
  lastBiz = choice;
  window.dispatchEvent(new CustomEvent(BIZ_EVENT, { detail: choice }));
}
/** The business chosen before this listener started, if any. */
export const chosenBiz = (): BizChoice | null => lastBiz;

