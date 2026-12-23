/**
 * The example of a LONG box, as a small line under it (owner, 22 Dec 2026): the placeholder disappears when the person starts typing, this line stays, so the example is not lost halfway. Plain text, never a value; nothing when there is no example.
 */
export function ExampleLine({ text, id }: { text?: string | null; id?: string }) {
  if (!text) return null;
  return (
    <p id={id} data-part="example-line" className="m-0 mt-1 text-sm text-muted">
      {text}
    </p>
  );
}
