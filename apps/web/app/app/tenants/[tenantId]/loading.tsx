import { RouteSkeleton } from "@/components/v2/app/robust/RouteSkeleton";

// The skeleton of job BW for this part of the workspace: a loading file is what makes the fallback show when you move between pages of the same part (see app/app/loading.tsx). It is ONE boundary for the whole workspace: the pages that need a frame of their own shape have a loading.tsx of their own, Calls and Conversations take theirs from the address (RouteSkeleton), so that opening a call or a chat stays inside the page.
export default function Loading() {
  return <RouteSkeleton />;
}
