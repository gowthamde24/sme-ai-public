import "@/design/v2.css";
import { V2Frame, type V2FrameProps } from "@/components/v2/V2Frame";

export type { V2Theme } from "@/components/v2/V2Frame";

/**
 * The wrapper of every design-v2 page of the APP and of the sign-in screens (ADR 0060): V2Frame with the app's stylesheet. A page that does not render it gets none of the app's classes.
 * The public website uses SiteRoot (a much smaller stylesheet): never import this file from a website page, it would bring the whole app's CSS with it.
 */
export function V2Root(props: V2FrameProps) {
  return <V2Frame {...props} />;
}
