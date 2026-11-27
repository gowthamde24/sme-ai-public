"use client";

/** "Print / Save as PDF": the browser's own print dialog, which saves a PDF as well. The print rules (design/ds.css) show only the invoice sheet, on A4. */
export function PrintButton({ label }: { label: string }) {
  return (
    <button type="button" onClick={() => window.print()} data-part="invoice-print" className="inline-flex min-h-11 items-center rounded-md border border-edge bg-surface px-4 text-[15px] font-semibold text-ink hover:bg-surface-2">
      {label}
    </button>
  );
}
