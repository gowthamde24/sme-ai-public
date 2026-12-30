import { RouteSkeleton } from "@/components/v2/app/robust/Skeleton";
import { SkeletonShapes } from "@/components/v2/app/robust/SkeletonShapes";

/**
 * What every screen under /app shows while its data is on the way (job BW): the frame (menu, top bar) is already drawn by the layout, and the page area holds the shape of a page, announced once as "Loading…". The shapes are drawn on the server
 * (SkeletonShapes) and the small client frame shows the one the address asks for (RouteSkeleton; job fast-taps). After eight seconds it says it is taking longer than usual. A screen that has its own loading.tsx keeps it.
 */
export default function Loading() {
  return (
    <RouteSkeleton>
      <SkeletonShapes />
    </RouteSkeleton>
  );
}
