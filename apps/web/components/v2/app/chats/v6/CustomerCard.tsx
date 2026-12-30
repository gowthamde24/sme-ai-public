import { ChevronLeft, ExternalLink, Phone } from "lucide-react";
import { IntentLink as Link } from "../../NavGroups"; // (prefetched when a pointer or a finger comes near, never all at once: a refresh of this screen empties the router cache and every Link in sight would be asked for again)

import type { DecisionResult } from "@/components/v2/app/today/actions-types";
import type { CustomerHead, TimelineItem } from "@/lib/api/customer-timeline";
import type { ThreadItem } from "@/lib/api/whatsapp";
import { chatTime } from "@/lib/chats/display";
import type { EditNameResult } from "@/lib/names/edit-name";
import { HISTORY_MAX, notInChat } from "@/lib/chats/history";

import { EditName } from "../../name/EditName";
import { makeT, type Words } from "../../words";
import { QuoteOutcome } from "./Lazy";
import { LoadFailed, ProfilePhotos, type ProfilePhoto } from "./ProfileExtras";
import { quietButton } from "@/components/v2/quiet-button";

/** Customer card data that could be read; each part is null when its read failed (the card says so in that part's place and still draws the rest). */
export type CustomerCardProps = {
  words: Words;
  base: string;
  leadId: string;
  name: string;
  head: CustomerHead | null;
  timeline: readonly TimelineItem[] | null;
  /** the source in words (Lead Desk's own word for it), null when unknown */
  source: string | null;
  now: number;
  approve: ((quoteId: string, type: string) => Promise<DecisionResult>) | null;
  /** "Edit name": the name the box starts with and the bound server action; null = this role may not (or the person could not be read) */
  editName?: { name: string; save: (name: string) => Promise<EditNameResult> } | null;
  /** phone: back to the chat */
  backHref: string;
  /** every picture of this chat that was read (the open chat's messages); more come with the API's own list of one chat's photos */
  photos?: readonly ProfilePhoto[];
};

/** The pictures in a chat's messages, oldest first, one entry each (the profile's "Photos and files"). */
export function photosOf(items: readonly ThreadItem[]): ProfilePhoto[] {
  return [...items]
    .sort((a, b) => a.at.localeCompare(b.at))
    .filter((m) => m.direction === "out") // the profile shows what the SHOP sent; a customer's photos are not kept by us and nothing is promised about them
    .flatMap((m) => (m.media ?? []).map((p) => ({ id: `${m.id}-${p.position}`, thumb: p.thumb_url, large: p.url ?? null, at: m.at, from: m.direction })));
}

const row = (label: string, value: string | null) => (value ? { label, value } : null);
const h4 = "m-0 mb-1.5 text-[11.5px] font-bold uppercase tracking-[0.08em] text-muted";

/**
 * The right column of the Chats page (approved mock): CUSTOMER (name, where from, interested in, how many, budget, event: the profile the API already keeps, one line each with the value at the right), OPEN QUOTE (the amount with Approve) and HISTORY (what the chat beside it does not show: calls, visits, quotes, orders, follow-ups and outcomes, newest
 * first, each with its time and an orange dot; the messages are in the chat). It reads the customer's lead and timeline; a read that fails says so in its place. The number is not shown. On a phone it is its own screen, reached from the chat.
 */
export function CustomerCard({ words, base, leadId, name, head, timeline, source, now, approve, editName = null, backHref, photos = [] }: CustomerCardProps) {
  const t = makeT(words);
  const p = head?.profile ?? null;
  const facts = [row(t("chats6.card.name"), name), row(t("chats6.card.source"), source), row(t("chats6.profile.lang"), head?.language ? (words[`today.lang.${head.language}`] ?? head.language) : null), row(t("chats6.card.interested"), p?.product ?? null), row(t("chats6.card.quantity"), p?.quantity ?? null), row(t("chats6.card.budget"), p?.budget ?? null), row(t("chats6.card.event"), p?.timeline ?? null)].filter((x): x is { label: string; value: string } => x !== null);
  const quote = timeline?.find((i) => i.kind === "quote" && (i.target.type === "quote" || i.target.type === "material_quote") && /^[0-9a-f-]{36}$/.test(i.target.id));
  const total = quote?.detail.total_paise;
  const history = (timeline ?? []).filter(notInChat).slice(0, HISTORY_MAX);
  const callsAndVisits = (timeline ?? []).filter((i) => i.kind === "call" || i.kind === "visit" || i.kind === "follow_up").slice(0, 8);
  const quotesAndOrders = (timeline ?? []).filter((i) => i.kind === "quote" || i.kind === "order").slice(0, 8);
  return (
    <aside className="flex min-w-0 flex-col gap-[18px] p-4 text-[13px]" data-chat="customer" aria-label={t("chats6.card.title")}>
      <Link href={backHref} className={`${quietButton} self-start lg:hidden`} data-part="card-back">
        <ChevronLeft aria-hidden="true" className="size-4 shrink-0" />
        {t("chats6.card.back")}
      </Link>
      <section aria-labelledby="cc-customer">
        <h3 id="cc-customer" className={h4}>
          {t("chats6.card.title")}
        </h3>
        {editName ? (
          <div className="mb-2">
            <EditName words={words} name={editName.name} save={editName.save} />
          </div>
        ) : null}
        {head === null ? (
          <LoadFailed text={t("chats6.profile.failed")} retry={t("chats6.profile.retry")} />
        ) : facts.length > 1 ? (
          <dl className="m-0">
            {facts.map((f) => (
              <div key={f.label} className="flex justify-between gap-3 border-b border-line py-1.5">
                <dt className="text-muted">{f.label}</dt>
                <dd className="m-0 text-right text-ink [overflow-wrap:anywhere]">{f.value}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p className="m-0 text-sm text-muted">{t("chats6.card.nofacts")}</p>
        )}
        <div className="mt-2 flex flex-wrap gap-2">
          <Link href={`${base}/customers/${leadId}`} className={quietButton} data-part="profile-call">
            <Phone aria-hidden="true" className="size-4" />
            {t("chats6.call")}
          </Link>
          <Link href={`${base}/customers/${leadId}`} className={quietButton} data-part="chat-open-customer">
            {t("chats6.card.open")}
            <ExternalLink aria-hidden="true" className="size-3.5" />
          </Link>
        </div>
      </section>
      <div data-part="profile-check-slot" className="flex flex-col items-start gap-2" />
      <section aria-labelledby="cc-photos" data-part="profile-photos-section">
        <h3 id="cc-photos" className={h4}>
          {t("chats6.profile.photos")}
        </h3>
        <ProfilePhotos
          photos={photos}
          words={{ open: t("chats6.profile.photos"), of: t("chats6.profile.photo.of"), prev: t("chats6.profile.photo.prev"), next: t("chats6.profile.photo.next"), close: t("chats6.profile.photo.close"), empty: t("chats6.profile.photos.none") }}
        />
      </section>
      <section aria-labelledby="cc-calls" data-part="profile-calls">
        <h3 id="cc-calls" className={h4}>
          {t("chats6.profile.calls")}
        </h3>
        {timeline === null ? (
          <LoadFailed text={t("chats6.profile.failed")} retry={t("chats6.profile.retry")} />
        ) : callsAndVisits.length === 0 ? (
          <p className="m-0 text-sm text-muted">{t("chats6.profile.calls.none")}</p>
        ) : (
          <ul className="m-0 list-none p-0">
            {callsAndVisits.map((h, i) => (
              <li key={`${h.kind}-${h.at}-${i}`} data-kind={h.kind} className="py-1.5 [overflow-wrap:anywhere]">
                <span className="text-muted">{chatTime(h.at, now, t("chats6.yesterday"))} · </span>
                {h.text}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="cc-orders" data-part="profile-orders">
        <h3 id="cc-orders" className={h4}>
          {t("chats6.profile.orders")}
        </h3>
        {timeline === null ? (
          <LoadFailed text={t("chats6.profile.failed")} retry={t("chats6.profile.retry")} />
        ) : quotesAndOrders.length === 0 ? (
          <p className="m-0 text-sm text-muted">{t("chats6.profile.orders.none")}</p>
        ) : (
          <ul className="m-0 list-none p-0">
            {quotesAndOrders.map((h, i) => (
              <li key={`${h.kind}-${h.at}-${i}`} data-kind={h.kind} className="py-1.5 [overflow-wrap:anywhere]">
                <span className="text-muted">{chatTime(h.at, now, t("chats6.yesterday"))} · </span>
                {h.text}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="cc-quote" data-part="chat-quote">
        <h3 id="cc-quote" className={h4}>
          {t("chats6.card.quote")}
        </h3>
        {quote ? (
          <QuoteOutcome
            words={words}
            base={base}
            variant="chat"
            sub={quote.text}
            quote={{ quoteId: quote.target.id, type: quote.target.type === "material_quote" ? "material_quote" : "quote", state: quote.detail.status === "draft" ? "waiting" : quote.detail.status === "approved" ? "approved" : "other", totalPaise: typeof total === "number" && Number.isInteger(total) && total >= 0 ? total : null }}
            approve={approve}
          />
        ) : (
          <p className="m-0 text-sm text-muted">{timeline === null ? t("chats6.card.unread") : t("chats6.card.noquote")}</p>
        )}
      </section>
      <details open data-part="chat-history" className="group">
        <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 rounded-md [&::-webkit-details-marker]:hidden">
          <h3 id="cc-history" className={`${h4} m-0`}>
            {t("chats6.card.history")}
          </h3>
          <span aria-hidden="true" className="text-muted transition-transform group-open:rotate-180">
            ⌄
          </span>
        </summary>
        {timeline === null ? (
          <p className="m-0 text-sm text-muted">{t("chats6.card.unread")}</p>
        ) : history.length === 0 ? (
          <p className="m-0 text-sm text-muted">{t("chats6.card.nohistory")}</p>
        ) : (
          <ol className="m-0 list-none p-0">
            {history.map((h, i) => (
              <li key={`${h.kind}-${h.at}-${i}`} data-kind={h.kind} className="flex gap-2.5 py-1.5">
                <i aria-hidden="true" className="mt-[5px] size-2 shrink-0 rounded-full bg-brand not-italic" />
                <span className="[overflow-wrap:anywhere]">
                  <span className="text-muted">{chatTime(h.at, now, t("chats6.yesterday"))} · </span>
                  <span className="sr-only">{t(`chats6.kind.${h.kind}`)}: </span>
                  {h.text}
                </span>
              </li>
            ))}
          </ol>
        )}
      </details>
    </aside>
  );
}
