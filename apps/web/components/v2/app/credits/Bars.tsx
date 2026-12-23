/**
 * The two bars of Credits and billing (23 Dec 2026). Server markup, no script. Drawn as SVG so a width is exact without an inline style. A bar is never the only sign: the words beside it say the same.
 */
const TRACK = "block h-3 w-full overflow-hidden rounded-full border border-edge bg-surface-2";

/** How much of a TRUE maximum is there: "₹88.50 of ₹499". `text` is what a screen reader says for the value. */
export function ProgressBar({ labelledBy, value, max, text, tone = "fill-brand-edge" }: { labelledBy: string; value: number; max: number; text: string; tone?: string }) {
  const v = Math.min(Math.max(value, 0), max);
  return (
    <div role="progressbar" aria-labelledby={labelledBy} aria-valuemin={0} aria-valuemax={max} aria-valuenow={v} aria-valuetext={text} className={TRACK}>
      <svg aria-hidden="true" focusable="false" viewBox="0 0 100 10" preserveAspectRatio="none" className="block size-full">
        <rect x="0" y="0" width={max > 0 ? (v / max) * 100 : 0} height="10" className={tone} />
      </svg>
    </div>
  );
}

export type Part = { key: string; label: string; paise: number; text: string };
const TONES = [["fill-brand-edge", "bg-brand-edge"], ["fill-ink", "bg-ink"], ["fill-muted", "bg-muted"]] as const;

/** One bar split into its parts, with the list of the parts below it in the same order (the list is what is read out; the bar itself is hidden from a screen reader, it says nothing more). A part of 0 is left out. */
export function SplitBar({ parts }: { parts: readonly Part[] }) {
  const shown = parts.filter((p) => p.paise > 0);
  const total = shown.reduce((a, p) => a + p.paise, 0);
  if (total <= 0) return null;
  const drawn = shown.map((p, i) => ({ key: p.key, x: (shown.slice(0, i).reduce((a, q) => a + q.paise, 0) / total) * 100, width: (p.paise / total) * 100 }));
  return (
    <div data-part="split">
      <div className={TRACK}>
        <svg aria-hidden="true" focusable="false" viewBox="0 0 100 10" preserveAspectRatio="none" className="block size-full">
          {drawn.map((d, i) => (
            <rect key={d.key} x={d.x + (i > 0 ? 0.4 : 0)} y="0" width={Math.max(d.width - (i > 0 ? 0.4 : 0), 0.4)} height="10" className={TONES[i % TONES.length][0]} />
          ))}
        </svg>
      </div>
      <ul className="m-0 mt-2 flex list-none flex-col gap-1 p-0">
        {shown.map((p, i) => (
          <li key={p.key} data-split={p.key} className="flex items-baseline gap-2 text-[15px] text-ink">
            <span aria-hidden="true" className={`size-2.5 shrink-0 rounded-sm ${TONES[i % TONES.length][1]}`} />
            <span className="min-w-0 flex-1">{p.label}</span>
            <span className="shrink-0 font-semibold tabular-nums">{p.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
