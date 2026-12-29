"""API-facing models: the Today screen, AI usage, the helpers' status (job AD / D3).

Money is integer paise.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.telephony.models import CallBackOut

AgentKey = Literal[
    "main",
    "lead_finder",
    "researcher",
    "requirement_analyst",
    "quote_writer",
    "followup_desk",
    "order_desk",
]
# the order the office shows them in, always all seven
AGENT_ORDER: tuple[AgentKey, ...] = (
    "main",
    "lead_finder",
    "researcher",
    "requirement_analyst",
    "quote_writer",
    "followup_desk",
    "order_desk",
)


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TodayCards(_Out):
    waiting: int
    money_held_paise: int
    orders_open: int


class Target(_Out):
    """Where "Open" goes for an item: a quote, a lead (its follow-ups), an enquiry, an order, a message held for approval or a call request."""

    # material_quote: the building-materials quote; campaign: a message campaign; fees: the school's fee list (the id is the workspace's)
    type: Literal["quote", "lead", "enquiry", "order", "outbox_message", "call_request", "outreach_batch", "billing", "support_access", "material_quote", "campaign", "fees", "phone_call", "message", "calls", "price_list", "lead_sources", "connectors", "whatsapp"]
    id: uuid.UUID


class NeedsYouItem(_Out):
    kind: Literal[
        "quote_approval",
        "followup_due",
        "order_money_held",
        "outbox_approval",
        "call_approval",
        "outreach_paused",
        "hot_lead_waiting",
        "topup_low",
        "topup_empty",
        # 4 Nov 2026 (migration 20261228100000): a draft materials quote, a draft campaign, a school's overdue fees (a count and a total, no name)
        "material_quote_approval",
        "campaign_approval",
        "fees_overdue",
        # 5 Nov 2026 (migration 20261231160000): a caller asked for a person; the team calls back (POST /calls/{id}/handled takes it off)
        "person_requested",
        # 5 Nov 2026 (migration 20261231180000): a caller picked a free visit slot; a member books it in Visits, then marks the call done
        "visit_requested",
        # 27 Dec 2026 (migration 20261231998855, only with CALL_VISIT_CHANGES): a caller wants to move or cancel a visit they have; a member accepts or declines (POST /visit-changes/{id}/decision)
        "visit_change_requested",
        # 6 Nov 2026 (migration 20261231280000): our Cartesia cap, in the platform owner's workspace only: the day at 80 / 100 percent of its limit, the month at 80 / 100 percent of the plan
        "voice_credits",
        # 17 Nov 2026 (migration 20261231980500): a customer the shop already knows enquired again through a live source (a form, Meta, IndiaMART ...); it leaves when a person takes the lead on
        "enquired_again",
        # 20 Nov 2026 (migration 20261231986800): WhatsApp sent one of our messages (a template) back (rejected, paused or disabled); the owner changes it in Chats, Templates
        "message_needs_change",
        # 28 Nov 2026 (migration 20261231989000): the workspace has a phone line but no price list, so the phone assistant cannot answer prices; opens the price list
        "phone_needs_prices",
        # 24 Nov 2026 (migration 20261231992210): the call balance is under about 4 minutes of calls and no included minutes are left; the item opens the top-up page (target billing)
        "credits_low",
        # 25 Nov 2026 (migration 20261231992420): the scheduled IndiaMART pull found the workspace's own key refused (keys last 7 days); the item opens the Lead sources page (target lead_sources); only once INDIAMART_PULL is on
        "indiamart_key_expired",
        # 25 Nov 2026 (migration 20261231992330): a connected CRM or sheet gave up on a result; the item opens Connectors
        "crm_push_failing",
        # 26 Dec 2026 (migration 20261231998841): Meta refuses this business's first WhatsApp messages because the account has no payment method; one item while it lasts; opens Settings, WhatsApp (target whatsapp)
        "whatsapp_payment_needed",
        # 27 Dec 2026 (migration 20261231998844): the automatic reply handled 5,000 messages in 24 hours and pauses; one item while it lasts; opens the chats (target whatsapp)
        "auto_replies_paused",
        # 29 Dec 2026 (migration 20261231998875, only while pricing.settings.reply_price_since is set): the price of automatic replies; one of these at a time, ref "used|free_limit|price_credits_per_100|wallet_credits|resets_on"; opens the top-up page (target billing)
        "reply_free_80",
        "reply_free_used",
        "reply_free_used_add_credits",
        "reply_credits_low",
        "reply_credits_empty",
        "reply_paid_from_first",
        # 26 Nov 2026 (migration 20261231992500): an extra line's monthly renewal could not be paid (grace days, or paused); the item opens the top-up page (target billing)
        "line_renewal",
        # 1 Dec 2026 (migration 20261231994000): an incoming call after which a person owes the caller a call or an answer; cleared by marking the call handled
        "follow_up_owed",
        # 25 Dec 2026 (migration 20261231998838, only with HUNG_UP_CALL_BACK): somebody hung up before they were helped, or we could not take the call; one item per number, 7 days; cleared by marking the call handled, or by itself when they call again and are helped
        "hung_up",
        # 27 Dec 2026 (migration 20261231998861): perhaps the person asked not to be called; no automatic call to them until the Owner or an Admin has answered (POST /calls/{id}/refusal-answer). Beside the call's other items, with the same id
        "refusal_to_check",
        # 16 Dec 2026 (migration 20261231998200): the workspace turned Require my OK on and support asked to look; the Owner allows or declines (target support_access: Settings, Privacy, Support visits)
        "support_asks",
    ]
    id: uuid.UUID
    customer: str
    city: str | None
    agent: Literal["quote_writer", "followup_desk", "order_desk"]
    summary: str
    # 9 Dec 2026: what the sentence was made from, so a screen can word it in its own language (a number, a closed word, a time or a template's name; never a person's data). With `kind` and `amount_paise`.
    ref: str = ""
    at: datetime
    amount_paise: int | None
    target: Target
    from_test_call: bool = False   # audit 22 Dec (item 25): the item came from a test call (sandbox or simulated); still listed, the screen marks it "From a test call"
    call_back: CallBackOut | None = None   # the caller's number, on the items about a call somebody must return (a person asked, a visit asked, a follow-up owed); Owner, Admin, Sales; gone when done


class RecentStep(_Out):
    kind: Literal["order_step"]
    order_ref: str
    customer: str
    text: str
    at: datetime
    target: Target


class SentOnRequestLine(_Out):
    count: int
    sentence: str   # a server sentence, e.g. "3 sent on request today" (docs/contracts/send-on-request.md)


class TodayOut(_Out):
    cards: TodayCards
    needs_you: list[NeedsYouItem]
    recent: list[RecentStep]
    sent_on_request: SentOnRequestLine | None = None   # only while SEND_ON_REQUEST is on and something went today; no new card type


class AiUsageOut(_Out):
    spent_paise: int
    cap_paise: int
    left_paise: int


class AiUsagePercentOut(_Out):
    """AI usage as the owner sees it (job AK / K2): how much of today's and this month's allowance is used, never an amount. `state`: ok, warn (80 % or more of either), light (100 % of either: a lighter model answers until the reset, nothing stops) or paused (300 % of either: only the AI pauses)."""

    today_percent: int
    month_percent: int
    resets_at_today: datetime
    resets_at_month: datetime
    state: Literal["ok", "warn", "light", "paused"]


class AiUsageWeekOut(_Out):
    """This week's (Monday to Sunday, India time) use of the AI allowance as one percentage, never an amount or a count: an even share of the month's allowance (job AS)."""

    week_percent: int
    resets_at_week: datetime


class LastEvent(_Out):
    text: str
    at: datetime
    # the screen that shows what happened (a quote, a lead, an enquiry, an order); null when it has none (a chat with the Main agent)
    target: Target | None = None


class AgentStatusOut(_Out):
    agent: AgentKey
    state: Literal["idle", "working", "not_available", "switched_off"]
    job: str
    last_event: LastEvent | None
    # why a helper that exists is off, in closed words (null when it is on, and for the helpers that have no switch of their own): platform_off = the system's switch; not_open_for_workspace = the helper is
    # allow-listed per workspace and this one is not on the list yet; workspace_off = the workspace's own switch (first run); helper_off = the Owner switched this helper off
    why_off: Literal["platform_off", "not_open_for_workspace", "workspace_off", "helper_off"] | None = None


class CallMinutes(_Out):
    used: int
    total: int | None   # None: no ceiling (pay as you go)


class AiUsageMeter(_Out):
    used_paise: int
    allowance_paise: int | None
    period: Literal["month"]


class NavCountsOut(_Out):
    """The sidebar's counts (docs/contracts/nav-counts.md). Every number may be null: not known, or not for this person; 0 means known, none."""

    needs_you: int | None
    prospects_needing_owner: int | None
    lead_desk_waiting: int | None = None   # Lead Desk's own rows Today adds (plans to approve, callbacks due, paused rules/tasks, new hot leads)
    new_leads: int | None
    live_calls: int | None
    unread_chats: int | None
    followups_due: int | None
    visits_today: int | None
    quotes_waiting: int | None
    ai_team_working: int | None
    call_minutes: CallMinutes | None
    ai_usage: AiUsageMeter | None
    plan: str | None
    as_of: datetime
    # added 22 Dec 2026: true = a follow-up policy is in force for the workspace today (and the follow-ups job is on); false = none; null = could not be read, or not for this role (Viewer)
    followups_on: bool | None = None
    # added 27 Dec 2026: how many repeated visit requests (same person, same time) `needs_you` already leaves out; null = none were looked for (or the read failed)
    visit_repeats: int | None = None


class BriefingOut(_Out):
    """The numbers of Today's briefing line and nothing else (under 1 KB; docs/contracts/today-briefing.md): counts by the caller's role, null = not known or not for you. The same read as the sidebar's counts, kept 5 s
    per person and dropped when that person writes."""

    needs_you: int | None
    new_leads: int | None
    visits_today: int | None
    unread_chats: int | None
    followups_due: int | None
    quotes_waiting: int | None
    live_calls: int | None
    as_of: datetime


class AgentSwitchOut(_Out):
    """One helper's own switch for this workspace (docs/contracts/agents-switches.md). `can_switch` false: `reason_locked` says why (`platform`: the platform has it off; `workspace_off`: the
    workspace's AI helpers are off; `not_built`: this helper is a feature, not an agent, and has no switch of its own yet)."""

    agent: AgentKey
    enabled: bool
    can_switch: bool
    reason_locked: Literal["platform", "workspace_off", "not_built"] | None
    done_today: int | None


class AgentSwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)   # only true or false: "no" or 0 is refused
    enabled: bool
