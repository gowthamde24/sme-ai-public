import { PageSkeleton } from "@/components/v2/app/robust/Skeleton";

/** The shape of this page while its data is on the way (job fast-taps): a tap answers at once with a frame like the page, not the general one. */
export default function Loading() {
  return <PageSkeleton shape="split" />;
}
