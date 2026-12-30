import "@/design/v2-site.css";
import { V2Frame, type V2FrameProps } from "@/components/v2/V2Frame";

/**
 * The wrapper of every page of the PUBLIC WEBSITE, of the shared 404 and of the cookie notice: V2Frame with the website's own stylesheet (design/v2-site.css), not the app's (design/v2.css).
 */
export function SiteRoot(props: V2FrameProps) {
  return <V2Frame {...props} />;
}
