const bar = "rounded-lg bg-surface-2 motion-safe:animate-pulse";

/**
 * The shapes a page can have while its data is on the way (job fast-taps), drawn on the SERVER: nothing here is JavaScript for the phone. All four are in the page and the one asked for is shown by the frame's own `data-shape`
 * (`group-data-[shape=…]`): `cards` the general one; `list` a title, filters and rows; `split` a list with the open item beside it (from a laptop up); `form` stacked sections. The frame (Skeleton.tsx) says which.
 */
function Rows({ n = 6 }: { n?: number }) {
  return (
    <div className="flex flex-col gap-2">
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="flex items-center gap-3 rounded-xl border border-line bg-surface p-3">
          <div className={`${bar} size-10 shrink-0 rounded-full`} />
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className={`${bar} h-4 w-1/2`} />
            <div className={`${bar} h-3 w-4/5`} />
          </div>
          <div className={`${bar} hidden h-4 w-12 sm:block`} />
        </div>
      ))}
    </div>
  );
}

export function SkeletonShapes() {
  return (
    <>
      <div className="hidden flex-col gap-4 group-data-[shape=cards]:flex">
        <div className={`${bar} h-10 w-2/3 max-w-sm`} />
        <div className={`${bar} h-5 w-full max-w-xl`} />
        <div className="mt-2 grid gap-4 md:grid-cols-2">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-5">
              <div className={`${bar} h-6 w-1/2`} />
              <div className={`${bar} h-4 w-full`} />
              <div className={`${bar} h-4 w-5/6`} />
              <div className={`${bar} h-10 w-1/3`} />
            </div>
          ))}
        </div>
      </div>
      <div className="hidden flex-col gap-4 group-data-[shape=list]:flex group-data-[shape=split]:flex">
        <div className={`${bar} h-10 w-2/3 max-w-sm`} />
        <div className="flex gap-2">
          {[0, 1, 2].map((i) => (
            <div key={i} className={`${bar} h-9 w-20 rounded-full`} />
          ))}
        </div>
        <div className="grid gap-4 lg:group-data-[shape=split]:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <Rows />
          <div className="hidden flex-col gap-3 rounded-xl border border-line bg-surface p-5 lg:group-data-[shape=split]:flex">
            <div className={`${bar} h-6 w-1/2`} />
            <div className={`${bar} h-4 w-full`} />
            <div className={`${bar} h-4 w-5/6`} />
            <div className={`${bar} h-24 w-full`} />
          </div>
        </div>
      </div>
      <div className="hidden flex-col gap-4 group-data-[shape=form]:flex">
        <div className={`${bar} h-10 w-2/3 max-w-sm`} />
        {[0, 1, 2].map((i) => (
          <div key={i} className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-5">
            <div className={`${bar} h-5 w-1/3`} />
            <div className={`${bar} h-11 w-full`} />
            <div className={`${bar} h-11 w-full`} />
          </div>
        ))}
      </div>
    </>
  );
}
