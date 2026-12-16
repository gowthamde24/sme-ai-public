import type { Result } from "@/lib/staff/source";
import { TEXT } from "@/lib/staff/words";

const NOT_ON = "Not available yet. This part of the console is not switched on on this server yet. Nothing is wrong; the rest of the console works.";

/** A read that did not answer, as one calm card in its place: 404 = this server does not have the route yet ("Not available yet"); anything else = could not load, with the reference. Never the whole console. */
export function MissingCard({ got, title }: { got: Result<unknown> & { ok: false }; title: string }) {
  const off = got.failure === "not_found";
  return (
    <section className="sc-card sc-pad" data-part={off ? "not-on" : "not-loaded"} aria-label={title}>
      <h2 className="sc-h2">{title}</h2>
      <p className="sc-note">{off ? NOT_ON : got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody}</p>
    </section>
  );
}
