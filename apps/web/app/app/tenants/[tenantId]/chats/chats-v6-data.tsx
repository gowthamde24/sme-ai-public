import { ChatsV6 } from "@/components/v2/app/chats/v6/ChatsV6";
import { helpTipFor } from "@/components/v2/app/help/help-tip";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { readQueuedAndHello } from "@/lib/api/chat-queue";
import { isCanonicalUuid } from "@/lib/api/crm";
import { fetchCustomerHead } from "@/lib/api/customer-timeline";
import { getOutboxSettings, listOutboxApprovals, type OutboxMessage } from "@/lib/api/outbox";
import { settle } from "@/lib/api/part";
import { getThread, listChatTemplates, listConversations } from "@/lib/api/whatsapp";
import { readWhatsappLink } from "@/lib/chats/whatsapp-link";
import { readHistory } from "@/lib/chats/history";
import { readOffList, switchOn } from "@/lib/chats/assistant-switch";
import { assistantOn, parseChatFilter, replyMode } from "@/lib/chats/handling";
import { leadTitle } from "@/lib/lead-desk/leads";
import { nameToEdit } from "@/lib/names/edit-name";
import { mayEditName } from "@/lib/names/may-edit";
import { chatQueueScreens, priceSaveScreens, teachScreens } from "@/lib/screens/flag";
import { previewAllowed } from "@/lib/screens/preview";
import { firstShown } from "@/components/v2/app/chats/v6/queue/queue-model";

import { approveCallQuoteAction } from "../calls/v6-actions";
import { sourceWords } from "../customers/[leadId]/customer-logic";
import { editContactNameAction } from "../edit-name-actions";
import { approveFromOutboxAction, editFromOutboxAction, rejectFromOutboxAction } from "../outbox/outbox-actions";
import { teachAction, undoTeachAction } from "../teach-actions";
import { listPhotoItemsAction, markReadAction, replyAction, replyStateAction, replyWithPhotosAction, sendTemplateAction } from "./actions";
import { checkNotCustomerAction, confirmCustomerAction, markNotCustomerAction } from "./customer-actions";
import { cancelQueuedAction, helloAgainAction, pollQueuedAction, queueMessageAction } from "./queue-actions";
import { setChatAssistantAction } from "./v6-actions";

/** The moment the page is drawn (ms), read once, so every "3h" on it agrees. */
const clock = (): number => Date.now();
const first = (v: string | string[] | undefined): string | undefined => (Array.isArray(v) ? v[0] : v);
const clean = (v: string | string[] | undefined): string => (first(v) ?? "").replace(/\s+/g, " ").trim().slice(0, 80);
const BEFORE = /^\d{4}-\d{2}-\d{2}T[0-9:.+Z-]{4,40}$/;

/**
 * The Chats page of design system v6 (DESIGN_V6), for /chats and /chats/[leadId] alike: the chats the API sent, the replies waiting for the owner's OK (the outbox's approvals, Owner and Admin), and for the open chat its thread, its customer and the customer's timeline. The role is the one the
 * page already read (Owner, Admin, Sales). Owner and Admin send, edit and decline the waiting reply and may flip the assistant; Sales reads and writes their own replies. A part that cannot be read says so in its place and the rest still draws. Nothing is sent from here by itself.
 */
const beforeOf = (sp: Record<string, string | string[] | undefined>): string | null => {
  const raw = first(sp.before);
  return raw && BEFORE.test(raw) ? raw : null;
};

/**
 * The reads of the list that need nothing of the person's role: started by the page AT ONCE, in the same breath as its read of the workspace (job fast-taps, 30 Dec 2026: the page used to read the workspace first and only then the chats,
 * two round trips one after the other on every tap). `approvals` is asked for everyone who is not a viewer; the page draws it only for those who may see it, and a viewer never reaches the page's drawing (they get the notice).
 */
export function startChatsV6Reads(o: { token: string; tenantId: string; searchParams: Record<string, string | string[] | undefined> }) {
  const { token, tenantId } = o;
  const reads = {
    list: settle(() => listConversations(token, tenantId, { limit: 50, before: beforeOf(o.searchParams) })),
    approvals: settle(() => listOutboxApprovals(token, tenantId, { limit: 50 })),
    off: readOffList(),
    sending: settle(() => getOutboxSettings(token, tenantId)),
  };
  // `settle` lets a refused session through (it goes to sign-in where the page awaits it): a read that is never awaited (the viewer's, the approvals of a role that does not decide) or that rejects before the page gets to it must not be an unhandled rejection
  for (const p of Object.values(reads)) p.catch(() => undefined);
  return reads;
}
export type ChatsEarly = ReturnType<typeof startChatsV6Reads>;

export async function ChatsV6Page(o: { token: string; tenantId: string; role: string; userId: string; leadId: string | null; searchParams: Record<string, string | string[] | undefined>; /** The reads the page already started (startChatsV6Reads), so they run beside its read of the workspace. */ early?: ChatsEarly }) {
  const { token, tenantId, role } = o;
  const lang = await getLang();
  const base = `/app/tenants/${tenantId}`;
  const filter = parseChatFilter(o.searchParams.filter);
  const q = clean(o.searchParams.q);
  const rawBefore = first(o.searchParams.before);
  const before = rawBefore && BEFORE.test(rawBefore) ? rawBefore : null;
  const asked = o.leadId && isCanonicalUuid(o.leadId) ? o.leadId : null;
  const decider = role === "owner" || role === "admin";

  const started = o.early ?? startChatsV6Reads({ token, tenantId, searchParams: o.searchParams });
  const [list, approvals, off, sending] = await Promise.all([started.list, decider || role === "sales" ? started.approvals : Promise.resolve(null), started.off, started.sending]);
  // C1 #1849 (28 Dec 2026): Sales may also read, send, edit and decline the waiting messages of a chat. The right is taken from the API's answer, not from the role's name: where the API still refuses Sales the list, they decide nothing (as before)
  const mayDecide = decider || (role === "sales" && approvals?.ok === true);
  const waitingBy = new Map<string, OutboxMessage>();
  if (approvals?.ok)
    for (const m of approvals.data.items)
      if (m.status === "needs_approval") {
        const seen = waitingBy.get(m.lead_id);
        if (!seen || seen.created_at < m.created_at) waitingBy.set(m.lead_id, m);
      }

  const words = wordsFor(lang, ["chats6.", "wa.", "nc.", "outbox.reason.", "outbox.flag.", "outbox.autooff", "apierr.", "dst.teach", "calls6.quote.", "today.err.", "today.lang.", "catalogue.thumb.", "catalogue.photo.", "outbox.failure.", "outcome.cat.", "ld.source.", "ename."], ["dta.btn.working", "palette.close", "pl.gst.link"]);
  const now = clock();
  const teach = decider && teachScreens() !== "off" ? { save: teachAction.bind(null, tenantId), undo: undoTeachAction.bind(null, tenantId) } : null;
  const approve = decider ? approveCallQuoteAction.bind(null, tenantId) : null;

  // on /chats with no chat chosen, a wide screen still shows THREE columns: the first chat that has a reply waiting for the owner (else the first one) is shown beside the list; a phone keeps showing the list (`defaultOpen`)
  const first_ = list.ok ? list.data.conversations : [];
  const preferred = asked === null ? (first_.find((c) => waitingBy.has(c.lead_id)) ?? first_[0])?.lead_id ?? null : null;
  const leadId = asked ?? preferred;
  let conversation = null;
  let customer = null;
  if (leadId) {
    const [thread, head, timeline, link] = await Promise.all([settle(() => getThread(token, tenantId, leadId)), settle(() => fetchCustomerHead(token, tenantId, leadId)), settle(() => readHistory(token, tenantId, leadId)), readWhatsappLink(token, tenantId, decider)]);
    const row = list.ok ? list.data.conversations.find((c) => c.lead_id === leadId) : undefined;
    const name = leadTitle(thread.ok ? (thread.data.display_name ?? thread.data.name) : (row?.display_name ?? row?.name), null, words["wa.chats.customer"] ?? "");
    const w = waitingBy.get(leadId);
    // the 24 hour window is closed: the composer offers the approved templates (a failed read is null and says so)
    // with CHAT_QUEUE_SCREENS the box is always there and the picker is not: the queued message is read instead (a read that fails counts as none; the 5-second poll fixes it)
    const writer = decider || role === "sales";
    const closed = thread.ok && !thread.data.window_open;
    const read = closed && writer && chatQueueScreens() !== "off" ? await readQueuedAndHello(token, tenantId, leadId).catch(() => ({ queued: null, hello: null })) : undefined;
    const queued = read?.queued;
    const templatesRead = closed && writer && queued === undefined ? await settle(() => listChatTemplates(token, tenantId, leadId)) : null;
    const templates = templatesRead === null ? undefined : templatesRead.ok ? templatesRead.data : null;
    // "Assistant: on" claims that the assistant answers this chat by itself: the switch is drawn only where it really does (C1's `auto_reply_available`; missing = it does not; planner, 23 Dec)
    const answersItself = thread.ok && (thread.data.autoReplyAvailable === true || row?.autoReplyAvailable === true);
    const switchState = !switchOn() || !answersItself ? ("hidden" as const) : decider ? ("free" as const) : ("locked" as const);
    if (thread.ok)
      conversation = {
        autoRead: asked !== null,
        userId: o.userId,
        leadId,
        name,
        thread: thread.data,
        waiting: w
          ? { id: w.id, reason: w.reason, source: w.source, text: w.text, language: w.language, media: w.media.map((m) => ({ position: m.position, thumb_url: m.thumb_url })), reasons: [...w.flags.map((f) => words[`outbox.flag.${f}`]), words[`outbox.reason.${w.reason}`]].filter((x): x is string => !!x) }
          : null,
        canDecide: decider,
        gstScreens: priceSaveScreens() !== "off",
        canJudge: mayDecide,
        canReply: decider || role === "sales",
        notConnected: link.connected === false && thread.data.channel !== "instagram",
        phoneApp: link.phoneApp && thread.data.channel !== "instagram",
        templates,
        queued: queued === undefined ? undefined : firstShown(queued),
        hello: read?.hello ?? null,
        // (also while the window is open: a queued message whose answer was lost is asked about before the same words are sent, M1)
        queue: !writer || chatQueueScreens() === "off" ? undefined : { queue: queueMessageAction.bind(null, tenantId, leadId), again: helloAgainAction.bind(null, tenantId, leadId), cancel: cancelQueuedAction.bind(null, tenantId, leadId), poll: pollQueuedAction.bind(null, tenantId, leadId) },
        assistantOn: assistantOn(thread.data.assistantEnabled ?? row?.assistantEnabled, off, leadId),
        switchState,
        teach,
        // "Is this a customer?": Yes for everyone who replies; "Not a customer" for the Owner only (owner's decision, 23 Dec)
        customer: writer ? { yes: confirmCustomerAction.bind(null, tenantId, leadId), check: role === "owner" ? checkNotCustomerAction.bind(null, tenantId, leadId) : null, mark: role === "owner" ? markNotCustomerAction.bind(null, tenantId, leadId) : null } : null,
        // "WhatsApp sending is a sample on staging" is said on staging only (the existing staging-only switch, PREVIEW_JOBS; production never has it)
        staging: previewAllowed(),
        actions: {
          reply: replyAction.bind(null, tenantId, leadId),
          replyState: replyStateAction.bind(null, tenantId),
          sendTemplate: sendTemplateAction.bind(null, tenantId, leadId),
          photoItems: writer ? listPhotoItemsAction.bind(null, tenantId) : null,
          replyPhotos: writer ? replyWithPhotosAction.bind(null, tenantId, leadId) : null,
          markRead: markReadAction.bind(null, tenantId, leadId),
          approve: approveFromOutboxAction.bind(null, tenantId),
          reject: rejectFromOutboxAction.bind(null, tenantId),
          edit: editFromOutboxAction.bind(null, tenantId),
          setAssistant: switchState === "free" ? setChatAssistantAction.bind(null, tenantId, leadId) : null,
        },
      };
    customer = { leadId, name, head: head.ok ? head.data : null, timeline: timeline.ok ? timeline.data : null, source: head.ok ? sourceWords(head.data.source, words) : null, approve, editName: head.ok && head.data.contactId && mayEditName(role) ? { name: nameToEdit(name), save: editContactNameAction.bind(null, tenantId, head.data.contactId) } : null };
  }
  const query = new URLSearchParams();
  if (filter !== "all") query.set("filter", filter);
  if (q) query.set("q", q);
  const olderHref = list.ok && list.data.next_before ? `${base}/chats?${new URLSearchParams([...query, ["before", list.data.next_before]])}` : null;
  return (
    <ChatsV6
      userId={o.userId}
      words={words}
      lang={lang}
      base={base}
      filter={filter}
      q={q}
      chats={list.ok ? list.data.conversations.filter((c) => !q || `${c.display_name ?? c.name ?? ""} ${c.company ?? ""} ${c.preview}`.toLowerCase().includes(q.toLowerCase())) : null}
      waiting={new Set(waitingBy.keys())}
      now={now}
      olderHref={olderHref}
      partial={olderHref !== null || before !== null}
      selectedId={leadId}
      defaultOpen={asked === null && leadId !== null}
      card={first(o.searchParams.card) === "1"}
      conversation={conversation}
      customer={customer}
      help={helpTipFor(lang, base, "chats", true)}
      connectHref={`${base}/integrations/whatsapp`}
      replyMode={replyMode(sending.ok ? sending.data : null, list.ok ? list.data.conversations : [])}
      settingsHref={role === "owner" ? `${base}/settings?section=agent` : null}
    />
  );
}
