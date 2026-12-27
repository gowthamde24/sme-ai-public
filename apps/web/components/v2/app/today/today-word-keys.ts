import type { TodayWords } from "./today-words";

/**
 * The keys of the words Today's client parts need, resolved by the SERVER in the person's language and handed down as props (`todayWords`). Kept apart from ./today-words.ts (`say`), which every client part imports: a module the
 * browser loads keeps every export another route uses, so this list lives where only the server (and the demo video's own chunk) reads it.
 */
export const TODAY_WORD_KEYS = [
  // WhatsApp cannot start conversations: the shop's account at Meta has no payment method (C1 whatsapp_payment_needed)
  "today.kind.payment", "today.kind.payment.row", "today.step.payment", "today.step.payment.row", "today.act.payment.chats", "today.cust.payment", "today.ns.payment",
  // the short words of the one-line rows on a desktop (the owner's target: "Call", "Quote", "Approve", "Store visit")
  "today.badge.call.row", "today.badge.price.row", "today.badge.promise.row", "today.badge.complaint.row", "today.badge.message.row", "today.badge.visit.row", "today.kind.quote.row", "today.kind.followup.row", "today.kind.order.row", "today.kind.hot.row", "today.kind.plan.row", "today.kind.callback.row", "today.kind.cap.row", "today.kind.callspaused.row", "today.act.approve.row", "today.act.callok.row", "today.act.visit.row", "today.act.vconfirm.row", "today.step.quote.row", "today.step.followup.row", "today.step.order.row", "today.step.hot.row", "today.step.plan.row", "today.step.callback.row", "today.step.cap.row", "today.step.callspaused.row", "today.kind.prospect.row", "today.step.prospect.row", "today.kind.prospect", "today.step.prospect", "today.prospect.needsok", "lf.act.call", "lf.act.skip", "today.sum.price", "today.sum.promise", "today.sum.complaint", "today.sum.reply_to_inbound", "today.sum.info", "today.sum.visit", "today.sum.followup", "today.sum.order_status", "today.sum.other", "today.topic.price", "today.topic.visit", "today.topic.quote", "today.topic.stock", "today.topic.order", "today.topic.delivery", "today.topic.and",
  "today.needsYou", "today.quote.open", "today.team", "today.state.draft", "today.kind.quote", "today.kind.followup", "today.step.quote", "today.kind.campaign", "today.kind.campaign.row", "today.step.campaign", "today.step.campaign.row", "today.kind.fees", "today.kind.fees.row", "today.step.fees", "today.step.fees.row", "today.kind.upsell", "today.kind.upsell.row", "today.step.upsell", "today.step.upsell.row", "today.kind.voice", "today.kind.voice.row", "today.step.voice", "today.step.voice.row", "today.fact.campaign", "today.fact.what", "today.step.followup", "today.step.order",
  "today.fact.customer", "today.fact.city", "today.fact.when", "today.fact.amount", "today.kind.order", "today.kind.hot", "today.kind.unknown", "today.kind.unknown.row", "today.step.unknown", "today.step.unknown.row", "today.kind.enquired", "today.kind.enquired.row", "today.step.enquired", "today.step.enquired.row", "today.sum.enquired", "today.sum.enquired.row", "today.kind.plan", "today.kind.callback", "today.kind.cap", "today.kind.callspaused", "today.step.hot", "today.step.plan", "today.step.callback", "today.step.cap", "today.step.callspaused", "today.fact.plan", "today.hint.nothingSent", "today.usage.title",
  "today.offline.again", "today.usage.left", "today.usage.aria", "today.hero.one", "today.hero.other", "today.hero.none", "today.over.some", "today.over.none", "today.over.notyet",
  "today.needs.count", "today.needs.more", "today.seeall.plain", "today.seeless", "today.row.details", "today.row.less", "today.empty", "today.badge.price", "today.badge.promise",
  // a caller who asked for a person (C1 #347)
  "today.badge.person", "today.badge.person.row", "today.title.person", "today.person.hint", "today.act.callback", "today.act.handled", "today.act.handled.row", "lf.v6.call_phone", "lf.v6.plan_visit", "today.act.enquired.done",
  // a caller nobody could help (25 Dec 2026, HUNG_UP_CALL_BACK)
  "today.badge.hungup", "today.badge.hungup.row", "today.title.hungup", "today.hungup.after", "today.hungup.after.one", "today.hungup.busy", "today.hungup.calls", "today.hungup.ending", "today.hungup.hint",
  // a caller who agreed a visit time (C1 #354)
  "today.title.visitcall", "today.title.visitcall.notime", "today.visitcall.hint", "today.act.book",
  // a to-do from a test call (C1 #1709, app audit item 25)
  "today.fromtest",
  // "Book this visit" from the call (C1, 22 Dec 2026)
  // the same person asked in several calls; the list of waiting visits (27 Dec 2026)
  "today.asked.times", "today.customer.ending", "today.needs.visits", "cr.range.clear",
  "calls6.bv.book", "calls6.bv.saves", "calls6.bv.name", "calls6.bv.name.hint", "calls6.bv.confirm", "calls6.bv.cancel", "calls6.bv.working", "calls6.bv.said", "calls6.bv.agreed", "calls6.bv.r.test_call", "calls6.bv.r.no_number", "calls6.bv.r.do_not_call", "calls6.bv.r.already_booked", "calls6.bv.r.visit_cancelled", "calls6.outcome.visit.open",
  // the number of a caller who asked to be called back (C1, 1 Dec 2026)
  "cb.t", "cb.call", "cb.kept", "cb.kept.hungup", "cb.dnc", "cb.none", "cb.copyfail", "lsrc.copy", "lsrc.copied",
  // "ask first": plans that left out people whose consent is unknown (owner, 14 Nov)
  "dst.af.ask_wa", "dst.af.confirm", "dst.af.confirm_q_call", "dst.af.confirm_q_send", "dst.af.confirm_yes", "dst.af.back", "dst.af.wa_sent", "dst.af.wa_none", "dst.af.blocked", "dst.af.r_no_opt_in", "dst.af.r_template", "dst.af.r_other", "dst.af.template_none", "dst.af.confirmed_plan", "dst.af.confirmed_task", "dst.af.err_state", "dst.af.err_nobody", "dst.af.err_forbidden", "dst.af.err_down", "dst.af.title", "dst.af.row", "dst.af.why", "dst.af.asked", "dst.af.dismiss", "dst.af.dismissed",
  "today.badge.complaint", "today.badge.message", "today.badge.call", "today.title.reply_to_inbound", "today.title.info", "today.title.visit", "today.title.followup",
  "today.title.order_status", "today.title.other", "today.title.call", "today.customer.unknown", "today.customer.new", "today.customer.caller", "today.goes", "today.why", "today.lang.en", "today.lang.te",
  "today.lang.hi", "today.lang.kn", "today.lang.ta", "today.act.approve", "today.act.edit", "today.act.notnow", "today.act.save", "today.act.cancel", "today.act.callok",
  "today.act.visit", "today.act.working", "today.edit.label", "today.edit.hint", "today.notext", "today.owneronly", "today.toast.sent", "today.toast.queued",
  "today.toast.queuedNow", "today.toast.blocked", "today.toast.rejected", "today.toast.edited", "today.toast.callok", "today.toast.visit", "today.err.mfa",
  "today.err.mfa.link", "today.err.state", "today.err.role", "today.err.stopped", "today.err.generic", "today.err.short", "today.block.switch_off",
  "today.block.stopped", "today.block.erased", "today.block.no_phone", "today.block.no_key", "today.block.no_opt_in", "today.block.daily_limit",
  "today.block.send_failed", "today.block.owner_rejected", "today.block.other", "today.ask.price", "today.ask.promise", "today.ask.visit", "today.ask.visit_changed", "today.ask.badge", "today.ask.badge.row", "today.ask.by", "today.overdue", "today.ask.hint.price", "today.ask.hint.promise", "today.ask.chat", "today.ask.chat.row", "today.ask.done", "today.visits.title", "today.visits.one", "today.visits.other", "today.visits.confirmed",
  "today.visits.reminder", "today.visits.requested", "today.visits.cal", "today.done.title", "today.done.reply_to_inbound.one", "today.done.reply_to_inbound.other",
  "today.done.info.one", "today.done.info.other", "today.done.visit.one", "today.done.visit.other", "today.done.followup.one", "today.done.followup.other",
  "today.done.order_status.one", "today.done.order_status.other", "today.done.other.one", "today.done.other.other", "today.done.quiet.one", "today.done.quiet.other",
  "today.done.empty", "today.done.link", "today.team.open", "agent.main", "agent.lead_finder", "agent.researcher", "agent.requirement_analyst", "agent.quote_writer",
  "agent.followup_desk", "agent.order_desk", "owl.mood.idle", "owl.mood.listening", "owl.mood.thinking", "owl.mood.answering", "owl.mood.resting", "common.open",
  "frame.notyet", "office.working", "office.idle", "office.switchedoff", "nav.item.office", "nav.item.settings", "ask.hero.note", "frame.ailight", "frame.aipaused",
  "frame.aipausednow", "today.badge.visit", "today.title.visit.proposed", "today.visit.when", "today.visit.party", "today.visit.purpose", "today.visit.hint", "today.act.vconfirm", "today.act.vchange",
  "today.act.vcancel", "visits.party.one", "visits.party.other", "visits.act.move", "visits.slot.day", "visits.slot.time", "visits.slot.pickday", "visits.slot.loading", "visits.slot.error",
  "visits.wa.box", "visits.wa.morning", "visits.wa.checking", "visits.wa.unknown", "visits.wa.none", "visits.wa.r.not_connected", "visits.wa.r.automatic_sending_off", "visits.wa.r.no_mobile", "visits.wa.r.stopped", "visits.wa.r.not_customer",
  "visits.wa.r.not_confirmed", "visits.wa.r.no_permission", "visits.wa.r.other_number", "visits.wa.r.first_message_not_approved", "visits.wa.r.advance",
  "visits.slot.free", "visits.slot.full", "visits.closed.date", "visits.closed.past", "visits.closed.weekday", "visits.closed.other", "outbox.stopped.title", "outbox.stopped.demo", "outbox.stopped.body", "outbox.gloss", "catalogue.thumb.alt", "catalogue.photo.none", "catalogue.photo.error",
  // why a held message waits, in our words (the API sends the closed word; 9 Dec 2026)
  "outbox.reason.auto_allowed", "outbox.reason.quiet_hours", "outbox.reason.owner_approved", "outbox.reason.money", "outbox.reason.commitment", "outbox.reason.complaint", "outbox.reason.model_flagged", "outbox.reason.uncertain", "outbox.reason.category_other", "outbox.reason.no_inbound_window", "outbox.reason.auto_off", "outbox.reason.switch_off", "outbox.reason.no_contact", "outbox.reason.no_phone", "outbox.reason.stopped", "outbox.reason.erased", "outbox.reason.no_opt_in", "outbox.reason.no_key", "outbox.reason.daily_limit", "outbox.reason.owner_rejected", "outbox.reason.send_failed",
  // a Needs-you card's sentence in the person's language, from the kind and `ref` (9 Dec 2026)
  "today.ns.quote", "today.ns.amount.none", "today.ns.followup", "today.ns.outbox", "today.ns.call", "today.ns.paused.complaints", "today.ns.hot", "today.ns.indiamart", "today.ns.two_step", "today.title.owed", "today.badge.owed", "today.badge.owed.row", "today.owed.hint", "today.owed.done", "today.act.opencall", "today.kind.crm", "today.kind.crm.row", "today.step.crm", "today.step.crm.row", "today.kind.key", "today.kind.key.row", "today.step.key", "today.step.key.row", "today.kind.twostep", "today.kind.twostep.row", "today.step.twostep", "today.step.twostep.row", "today.act.twostep.later", "today.cust.account", "today.kind.prices", "today.kind.prices.row", "today.step.prices", "today.step.prices.row", "today.cust.phone", "today.ns.prices", "today.ns.support", "today.kind.support", "today.kind.support.row", "today.step.support", "today.step.support.row", "today.cust.support", "today.ns.crm", "today.ns.crm.unknown", "today.ns.line", "today.ns.matquote", "today.ns.campaign", "today.ns.campaign.payment_due", "today.ns.campaign.fee_due", "today.ns.campaign.delivery_update", "today.ns.campaign.event", "today.ns.campaign.exam", "today.ns.campaign.holiday", "today.ns.campaign.other", "today.ns.visit", "today.ns.visit.unclear", "today.ns.owed.call", "today.ns.owed.call.time", "today.ns.owed.find", "today.ns.person", "today.ns.fees", "today.ns.fees.one", "today.ns.fees.other", "today.ns.fees.total.none", "today.ns.held", "today.ns.held.none", "today.ns.balance.low", "today.ns.credits.low", "today.sum.cap.minutes", "today.sum.cap.calls",
] as const;

/** The words of the client parts, from the server's `t`. */
export function todayWords(t: (key: string) => string): TodayWords {
  return Object.fromEntries(TODAY_WORD_KEYS.map((k) => [k, t(k)]));
}
