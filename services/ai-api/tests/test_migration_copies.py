"""T008 (owner review of commit 3b): the T008 migrations REPLACE three functions of earlier tickets (a Postgres function is replaced whole,
so the new text is a copy of the old one plus the T008 lines). Drift is the risk: a copy of an OLD definition would silently undo a later fix
(the cost-cap changes, the claim-home changes). This test pins it down:

  * the T008 definition is the LAST definition of that function in the whole migration history (nothing redefines it afterwards without
    this test noticing and someone re-copying);
  * compared with the latest EARLIER definition, T008 only ADDS lines, except for a short, named list of lines it deliberately changes.
"""

# ruff: noqa: E501

from __future__ import annotations

import difflib
import re
from pathlib import Path

import pytest

MIGRATIONS = sorted((Path(__file__).resolve().parents[3] / "supabase" / "migrations").glob("*.sql"))
T008 = [m for m in MIGRATIONS if "_t008_" in m.name]
FIRST_T008 = T008[0].name

# function -> the earlier lines T008 replaces on purpose (stripped), and why
CHANGED = {
    "public.start_agent_run": {
        "or p_input_sha256 is null or p_target_kind not in ('company', 'lead') or jsonb_typeof(v_refs) <> 'object'",  # + 'enquiry'
        "and e.lead_id is not distinct from v_lead and e.input_sha256 = p_input_sha256 and e.input_refs = v_refs then",  # + enquiry_id
        "or p_target_kind = 'lead' and not exists (select 1 from public.leads l where l.tenant_id = p_tenant_id and l.id = p_target_id) then",
        "(id, tenant_id, started_by, agent_name, agent_version, company_id, lead_id, expires_at,",  # + enquiry_id
        "(p_run_id, p_tenant_id, v_uid, p_agent_name, p_agent_version, v_company, v_lead, v_exp,",  # + v_enquiry
    },
    "app.erase_contact": set(),
    "app.erase_company": set(),
}


def definitions(name: str) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in MIGRATIONS:
        text = path.read_text()
        for m in re.finditer(rf"create (?:or replace )?function {re.escape(name)}\(", text):
            tail = text[m.start() :]
            end = (
                tail.index("\n$function$;") + 11
                if "AS $function$" in tail[:4000]
                else tail.index("\n$$;") + 4
            )
            found.append((path.name, tail[:end]))
    return found


def normalised(text: str) -> list[str]:
    lines = [line.rstrip() for line in text.split("\n")]
    lines[0] = lines[0].replace("create function", "create or replace function")
    return lines


T010_SUPPRESSION = "20261018090000_t010_suppression_keys.sql"
AT = "20261106090000_at_outbox.sql"


@pytest.mark.parametrize("name", sorted(CHANGED))
def test_the_t008_copy_is_the_last_definition_and_only_adds_lines(name: str) -> None:
    # T010 (below) replaces erase_contact again; this test pins T008's copy as the last definition BEFORE that migration
    defs = [d for d in definitions(name) if d[0] < T010_SUPPRESSION]
    assert defs[-1][0] in {m.name for m in T008}, (
        f"{name} is redefined after T008 ({defs[-1][0]}): re-copy it from that definition"
    )
    earlier = [d for d in defs if d[0] < FIRST_T008]
    mine = [d for d in defs if d[0] in {m.name for m in T008}]
    assert earlier and mine
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(mine[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    unexpected = [line for line in removed if line not in CHANGED[name]]
    assert not unexpected, f"{name}: the T008 copy drops lines of {earlier[-1][0]}: {unexpected}"


# ---------------------------------------------------------------------------------------------- T009 part 3
# Migration 20261017090000 replaces five functions of parts 1 and 2. Same rule: it must be the LAST definition, and compared with the latest earlier one it may only
# drop the lines named here (each is replaced by a line that adds COLLATE "C", a derived flag or the withdrawal guard).
PART3 = "20261017090000_t009_withdrawal_collation_repeat_flag.sql"
PART3_CHANGED = {
    "app.quote_build": {
        "select jsonb_agg(x order by x ->> 'sku') into v_pl from jsonb_array_elements(v_pl) x;",
        "'flags', (select coalesce(jsonb_agg(f order by f), '[]'::jsonb) from unnest(v_flags) f),",
        "'review', (select coalesce(jsonb_agg(f order by f), '[]'::jsonb) from unnest(v_review) f),",
    },
    "app.quote_price_version_normalised": {
        "select coalesce(jsonb_agg(item order by item ->> 'sku'), '[]'::jsonb) from ("
    },
    "app.quote_create_price_version": {
        "select jsonb_agg(x order by x ->> 'sku') into v_norm from jsonb_array_elements(v_norm) x;"
    },
    "app.quote_result_flags": {
        "as $$ select coalesce(array_agg(distinct x ->> 'code' order by x ->> 'code'), '{}') from jsonb_array_elements(p_result -> 'flags' -> 'reasons') x $$;"
    },
    "app.quote_guard_update": {
        "if (to_jsonb(new) - 'status' - 'approved_by' - 'approved_at' - 'approved_hash' - 'rejected_by' - 'rejected_at' - 'reject_code')",
        "is distinct from (to_jsonb(old) - 'status' - 'approved_by' - 'approved_at' - 'approved_hash' - 'rejected_by' - 'rejected_at' - 'reject_code') then",
    },
}


def block_definitions(name: str) -> list[tuple[str, str]]:
    """Every definition of `name`, from its `create` line to the first `$$;` after its `as $$` (right for one-line SQL functions too)."""
    found: list[tuple[str, str]] = []
    for path in MIGRATIONS:
        text = path.read_text()
        for m in re.finditer(rf"create (?:or replace )?function {re.escape(name)}\(", text):
            start = text.index("as $$", m.start()) + 5
            found.append((path.name, text[m.start() : text.index("$$;", start) + 3]))
    return found


@pytest.mark.parametrize("name", sorted(PART3_CHANGED))
def test_the_part3_copy_is_the_last_definition_and_only_drops_the_named_lines(name: str) -> None:
    defs = [
        d for d in block_definitions(name) if d[0] <= PART3
    ]  # slice 1 of the manual-price quote (below) replaces app.quote_build again
    assert defs[-1][0] == PART3, (
        f"{name} is redefined after part 3 ({defs[-1][0]}) or part 3 does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < PART3]
    assert earlier
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    unexpected = [line for line in removed if line not in PART3_CHANGED[name]]
    assert not unexpected, f"{name}: part 3 drops lines of {earlier[-1][0]}: {unexpected}"


# ---------------------------------------------------------------------------------------------- T009 step 3: the seed's seller state
SEED = "20261017090100_t009_seed_state_code.sql"
SEED_FN = "app.operator_seed_quote_reference_data"


def test_the_seed_copy_is_the_last_definition_and_changes_exactly_the_seller_state() -> None:
    defs = [
        d for d in block_definitions(SEED_FN) if d[0] < SMALL
    ]  # the small-fixes migration (below) changes the credit limit again
    assert defs[-1][0] == SEED, (
        f"{SEED_FN} is redefined after {SEED}: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < SEED]
    assert earlier
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    assert [line[1:].strip() for line in diff if line[0] == "-"] == [
        "'seller_state', 'TS', 'required_inputs', jsonb_build_array('delivery_state')));"
    ]
    assert [line[1:].strip() for line in diff if line[0] == "+"] == [
        "'seller_state', 'TG', 'required_inputs', jsonb_build_array('delivery_state')));"
    ]


# ---------------------------------------------------------------------------------------------- T010 part 1 (ADR 0020)
# Migration 20261018090000 replaces three functions. It must be the LAST definition of each, and compared with the latest earlier one it may only DROP the lines named here
# (lift_suppression: the Owner-or-Admin role check becomes the Owner-only check followed by the second factor). erase_contact and erase_tenant only ADD lines.
T010_CHANGED = {
    "app.erase_contact": set(),
    "app.erase_tenant": set(),
    "public.lift_suppression": {
        "if not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then",
        "raise exception 'only an owner or admin can lift a suppression' using errcode = '42501';",
    },
}


@pytest.mark.parametrize("name", sorted(T010_CHANGED))
def test_the_t010_copy_is_the_last_definition_and_only_drops_the_named_lines(name: str) -> None:
    defs = [
        d for d in definitions(name) if d[0] < "20261021090000_erased_marker.sql"
    ]  # (the erased-marker migration replaces the erasure functions again)
    assert defs[-1][0] == T010_SUPPRESSION, (
        f"{name} is redefined after T010 ({defs[-1][0]}) or T010 does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < T010_SUPPRESSION]
    assert earlier
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    unexpected = [line for line in removed if line not in T010_CHANGED[name]]
    assert not unexpected, f"{name}: T010 drops lines of {earlier[-1][0]}: {unexpected}"


# ---------------------------------------------------------------------------------------------- order conversion (ADR 0021)
# Migration 20261019090000 replaces two quote functions with the latest earlier definitions plus the SM237 lines. It must be the LAST definition of each, and compared with the
# latest earlier one it may only DROP the lines named here (approve_quote drops nothing; withdraw_approved_quote's HOOK comment becomes the SM237 check).
ORDERS = "20261019090000_order_conversion.sql"
ORDERS_CHANGED = {
    "public.approve_quote": set(),
    "public.withdraw_approved_quote": {
        "-- HOOK (order conversion, docs/plans/order-conversion.md): once an order exists for this quote the withdrawal is refused here"
    },
}


@pytest.mark.parametrize("name", sorted(ORDERS_CHANGED))
def test_the_order_copy_is_the_last_definition_and_only_drops_the_named_lines(name: str) -> None:
    # the review fixes (below) replace both functions again; this pins the order migration's copy as the last definition BEFORE that migration
    defs = [d for d in definitions(name) if d[0] < "20261020090000_review_fixes.sql"]
    assert defs[-1][0] == ORDERS, (
        f"{name} is redefined after order conversion ({defs[-1][0]}) or the order migration does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < ORDERS]
    assert earlier
    diff = list(
        difflib.unified_diff(normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0)
    )
    removed = [
        line[1:].strip() for line in diff if line.startswith("-") and not line.startswith("---")
    ]
    added = [
        line[1:].strip() for line in diff if line.startswith("+") and not line.startswith("+++")
    ]
    unexpected = [line for line in removed if line not in ORDERS_CHANGED[name]]
    assert not unexpected, f"{name}: order conversion drops lines of {earlier[-1][0]}: {unexpected}"
    # what it adds is the SM237 check and nothing else that touches the quote
    assert any("app.order_error('SM237')" in line for line in added), name
    assert not any("update public.quotes" in line for line in added if "SM237" not in line), name


def test_the_order_migration_is_the_last_to_define_the_two_quote_functions_and_nothing_after_it_does() -> (
    None
):
    later = [m.name for m in MIGRATIONS if m.name > ORDERS]
    for name in ORDERS_CHANGED:
        # manual-price slice 2 (below) replaces approve_quote once more, pinned by its own test
        assert all(
            d[0] <= "20261020090000_review_fixes.sql"
            or (name == "public.approve_quote" and d[0] == "20261030090000_manual_price_slice2.sql")
            for d in definitions(name)
        ), (name, later)


# ---------------------------------------------------------------------------------------------- review fixes (owner review of T010 part 1 and the order database)
# Migration 20261020090000 replaces functions of two earlier migrations with the LATEST definitions plus the lines named in its header. It must be the LAST definition of each; compared
# with the latest earlier one it may only drop a line that it re-adds (indentation aside) or that is named here.
REVIEW = "20261020090000_review_fixes.sql"
MARKER = "20261021090000_erased_marker.sql"
SMALL = "20261022090000_small_fixes.sql"
NOPRICE = "20261023090000_seed_without_price_list.sql"
REVIEW_CHANGED: dict[str, set[str]] = {
    "app.contacts_sync_suppression_keys": set(),
    "app.order_error": {"when 'SM234' then 'a refund needs the owner'"},
    "public.record_order_event": {
        "v_approver := case when 'REFUND_REQUIRES_OWNER_APPROVAL' = any (v_flags) or 'ADVANCE_OVERRIDE' = any (v_flags) then v_uid end;"
    },
    "public.withdraw_approved_quote": {
        "if exists (select 1 from public.orders o where o.tenant_id = z.tenant_id and o.quote_id = z.id) then"
    },
    "public.approve_quote": {
        "if exists (select 1 from public.quotes x join public.orders o on o.tenant_id = x.tenant_id and o.quote_id = x.id"
    },
}
# rewritten, not copied: only "it is the last definition" is pinned
REVIEW_REWRITTEN = ("app.order_stops_followups",)


@pytest.mark.parametrize("name", sorted(REVIEW_CHANGED))
def test_the_review_copy_is_the_last_definition_and_only_drops_the_named_lines(name: str) -> None:
    # the erased-marker migration (below) replaces the sync trigger again: pin the review migration's copy as the last definition BEFORE it
    defs = [d for d in definitions(name) if d[0] < MARKER]
    assert defs[-1][0] == REVIEW, (
        f"{name} is redefined after the review fixes ({defs[-1][0]}) or the review migration does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < REVIEW]
    assert earlier
    kept = {line.strip() for line in defs[-1][1].split("\n")}
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    unexpected = [line for line in removed if line not in REVIEW_CHANGED[name] and line not in kept]
    assert not unexpected, f"{name}: the review fixes drop lines of {earlier[-1][0]}: {unexpected}"


@pytest.mark.parametrize("name", REVIEW_REWRITTEN)
def test_a_rewritten_review_function_is_the_last_definition(name: str) -> None:
    defs = [d for d in definitions(name) if d[0] < MARKER]
    assert defs[-1][0] == REVIEW, f"{name} is redefined after the review fixes ({defs[-1][0]})"


# ---------------------------------------------------------------------------------------------- the erased marker (second review, step 0)
# Migration 20261021090000 replaces the two erasure functions and the sync trigger. Last definition; compared with the latest earlier one it may only drop a line it re-adds
# (indentation aside) or one named here.
MARKER_CHANGED: dict[str, set[str]] = {
    "app.order_stops_followups": {
        "select o.state, z.quote_no from public.orders o join public.quotes z on z.tenant_id = o.tenant_id and z.id = o.quote_id",
        "-- a newer approved quote of the lead that has no order yet: a new deal is being made, nothing stops",
        "select 1 from latest l join public.quotes q on q.lead_id = p_lead and q.status = 'approved' and q.quote_no > l.quote_no",
    },
    "app.erase_contact": {
        "if c.email is not null and k.email_hmac is not null",
        "and app.suppression_key_add(r.tenant_id, 'email', k.email_hmac, k.key_version, 'erased', c.id, auth.uid()) then",
        "if c.phone is not null and k.phone_hmac is not null",
        "and app.suppression_key_add(r.tenant_id, 'phone', k.phone_hmac, k.key_version, 'erased', c.id, auth.uid()) then",
    },
    "app.erase_tenant": {
        "if k.email_hmac is not null and app.suppression_key_add(r.tenant_id, 'email', k.email_hmac, k.key_version, 'erased', k.contact_id, auth.uid()) then",
        "if k.phone_hmac is not null and app.suppression_key_add(r.tenant_id, 'phone', k.phone_hmac, k.key_version, 'erased', k.contact_id, auth.uid()) then",
    },
    "app.contacts_sync_suppression_keys": {
        "-- ... and a key whose current suppression came from an ERASURE stays suppressed (a person erased by right is never re-contacted through a shared number)",
        "and not exists (select 1 from (select e.event, e.reason from suppression.key_events e where e.tenant_id = new.tenant_id and e.kind = 'email' and e.key_hmac = k.email_hmac",
        "order by e.seq desc limit 1) l where l.event = 'suppressed' and l.reason = 'erased') then",
        "and not exists (select 1 from (select e.event, e.reason from suppression.key_events e where e.tenant_id = new.tenant_id and e.kind = 'phone' and e.key_hmac = k.phone_hmac",
    },
}


@pytest.mark.parametrize("name", sorted(MARKER_CHANGED))
def test_the_marker_copy_is_the_last_definition_and_only_drops_the_named_lines(name: str) -> None:
    defs = [d for d in definitions(name) if d[0] < AT]  # job AT (below) copies two of them again
    assert defs[-1][0] == MARKER, (
        f"{name} is redefined after the erased marker ({defs[-1][0]}) or the marker migration does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < MARKER]
    assert earlier
    kept = {line.strip() for line in defs[-1][1].split("\n")}
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    unexpected = [line for line in removed if line not in MARKER_CHANGED[name] and line not in kept]
    assert not unexpected, (
        f"{name}: the marker migration drops lines of {earlier[-1][0]}: {unexpected}"
    )


# ---------------------------------------------------------------------------------------------- small fixes (owner review of rehearsal steps 0-3)
# Migration 20261022090000: A1 add_requirement_field (an exact retry replays on a confirmed requirement: lines are ADDED only) and A3 the seed's repeat credit limit (exactly one line changes).
def test_the_small_fixes_copy_of_add_requirement_field_is_the_last_definition_and_only_adds_lines() -> (
    None
):
    defs = definitions("public.add_requirement_field")
    # job CN replaces it once more (test_migration_copies_cn.py pins what changed): this test pins the small fixes' own copy
    assert defs[-1][0] in (SMALL, "20261123090200_cn_requirements.sql"), (
        f"add_requirement_field is redefined after the small fixes ({defs[-1][0]}): re-copy it from the latest definition"
    )
    mine = [d for d in defs if d[0] == SMALL]
    earlier = [d for d in defs if d[0] < SMALL]
    assert earlier and mine
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(mine[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    kept = {line.strip() for line in mine[-1][1].split("\n")}
    assert [line for line in removed if line not in kept] == []


def test_the_small_fixes_seed_changes_exactly_the_repeat_credit_limit() -> None:
    defs = [
        d for d in block_definitions(SEED_FN) if d[0] < NOPRICE
    ]  # the next migration (below) adds the skip switch
    assert defs[-1][0] == SMALL, (
        f"{SEED_FN} is redefined after the small fixes ({defs[-1][0]}): re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < SMALL]
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    assert [line[1:].strip() for line in diff if line[0] == "-"] == [
        "'repeat_advance_bps', 2500, 'net_days', 30, 'tax_mode', 'exclusive', 'rounding_mode', 'half_up', 'repeat_credit_limit_paise', 0,"
    ]
    assert [line[1:].strip() for line in diff if line[0] == "+"] == [
        "'repeat_advance_bps', 2500, 'net_days', 30, 'tax_mode', 'exclusive', 'rounding_mode', 'half_up', 'repeat_credit_limit_paise', 50000000,"
    ]


# ---------------------------------------------------------------------------------------------- seed without a price list (rehearsal step 5)
def test_the_seed_can_skip_the_price_list_and_changes_exactly_one_line() -> None:
    defs = [
        d for d in block_definitions(SEED_FN) if d[0] <= NOPRICE
    ]  # slice 1 of the manual-price quote (below) changes the seed's net-day line again
    assert defs[-1][0] == NOPRICE, (
        f"{SEED_FN} is redefined after {NOPRICE} ({defs[-1][0]}): re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < NOPRICE]
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    assert [line[1:].strip() for line in diff if line[0] == "-"] == [
        "if not exists (select 1 from public.price_list_versions v where v.tenant_id = v_tenant) then"
    ]
    assert [line[1:].strip() for line in diff if line[0] == "+"] == [
        "if not exists (select 1 from public.price_list_versions v where v.tenant_id = v_tenant) and coalesce(current_setting('app.seed_skip_price_list', true), '') <> 'on' then"
    ]


# ---------------------------------------------------------------------------------------------- T010 part 2, commit 2b: the blocker follows the engine's order
BLOCKER_FN = "app.followup_blocker_inner"
BLOCKER_ORDER = "20261025090000_t010_part2_blocker_order.sql"


def _code_lines(text: str) -> list[str]:
    """The statements of a function body, comments and blank lines dropped, whitespace stripped."""
    return [ln.strip() for ln in text.split("\n") if ln.strip() and not ln.strip().startswith("--")]


def test_the_blocker_order_copy_is_the_last_of_its_time_and_only_moves_one_block() -> None:
    defs = [
        d for d in block_definitions(BLOCKER_FN) if d[0] <= BLOCKER_ORDER
    ]  # later migrations may redefine it again (below)
    assert defs[-1][0] == BLOCKER_ORDER, (
        f"{BLOCKER_FN} is redefined after {BLOCKER_ORDER} ({defs[-1][0]}): re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < BLOCKER_ORDER]
    assert earlier
    old, new = _code_lines(earlier[-1][1]), _code_lines(defs[-1][1])
    # the same statements, reordered: nothing added, nothing dropped (the `create function` line becomes `create or replace function`)
    assert sorted(old[1:]) == sorted(new[1:]) and old[0] != new[0]
    assert old != new
    # and the moved block is the future-history check, now BEFORE the first stop flag
    moved = "return 'future_history';"
    assert old.index(moved) > old.index("return 'suppressed';")
    assert new.index(moved) < new.index("return 'suppressed';")
    assert (
        new.index("return 'suppressed';")
        < new.index("return 'replied';")
        < new.index("return 'closed';")
    )
    assert (
        new.index("return 'closed';")
        < new.index("return 'max_touches';")
        < new.index("return 'initial_outreach';")
    )


# ---------------------------------------------------------------------------------------------- T010 part 2, commit 4d: a retry of "ask for a draft" replays whatever the clock says
DRAFT_FN = "public.create_followup_draft"
DRAFT_REPLAY = "20261026090000_t010_part2_draft_replay.sql"


def test_the_draft_replay_copy_is_the_last_definition_and_changes_only_the_replay_condition() -> (
    None
):
    defs = block_definitions(DRAFT_FN)
    assert defs[-1][0] == DRAFT_REPLAY, (
        f"{DRAFT_FN} is redefined after {DRAFT_REPLAY} ({defs[-1][0]}): re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < DRAFT_REPLAY]
    assert earlier
    old = _code_lines("\n".join(normalised(earlier[-1][1])))
    new = _code_lines("\n".join(normalised(defs[-1][1])))
    diff = [
        line
        for line in difflib.unified_diff(old, new, lineterm="", n=0)
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    assert [line[1:] for line in diff if line[0] == "-"] == [
        "if v_exist.tenant_id = l.tenant_id and v_exist.lead_id = l.id and v_exist.channel::text = p_channel and v_exist.engine_version = p_engine_version",
        "and v_exist.request_text = p_request_text and v_exist.result_text = p_result_text then",
    ]
    assert [line[1:] for line in diff if line[0] == "+"] == [
        "if v_exist.tenant_id = l.tenant_id and v_exist.lead_id = l.id and v_exist.channel::text = p_channel then"
    ]


# ---------------------------------------------------------------------------------------------- T010 part 2, commit 5: the blocker's guard catches a MISSING array too
BLOCKER_ARRAYS = "20261027090000_t010_part2_blocker_missing_arrays.sql"


def test_the_blocker_arrays_copy_is_the_last_definition_and_changes_only_the_four_array_guards() -> (
    None
):
    defs = block_definitions(BLOCKER_FN)
    assert defs[-1][0] == BLOCKER_ARRAYS, (
        f"{BLOCKER_FN} is redefined after {BLOCKER_ARRAYS} ({defs[-1][0]}): re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < BLOCKER_ARRAYS]
    assert earlier
    old = _code_lines("\n".join(normalised(earlier[-1][1])))
    new = _code_lines("\n".join(normalised(defs[-1][1])))
    diff = [
        line
        for line in difflib.unified_diff(old, new, lineterm="", n=0)
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    removed, added = (
        [line[1:] for line in diff if line[0] == "-"],
        [line[1:] for line in diff if line[0] == "+"],
    )
    assert len(removed) == len(added) == 2
    # the same four tests, each now `coalesce(jsonb_typeof(x), '') <> 'array'`: a missing key is not a NULL that slips past the guard
    assert [
        r.replace("jsonb_typeof(", "coalesce(jsonb_typeof(").replace(
            ") <> 'array'", "), '') <> 'array'"
        )
        for r in removed
    ] == added
    assert sum(line.count("coalesce(jsonb_typeof(") for line in added) == 4


# ---------------------------------------------------------------------------------------------- manual-price quote, slice 1: net days per customer kind, GST fields
SLICE1 = "20261029090000_manual_price_slice1.sql"
NET_BY_KIND = "(case p_kind when 'new' then pol.new_net_days else pol.repeat_net_days end)"


def _changes(name: str, last: str = SLICE1) -> tuple[list[str], list[str]]:
    defs = [d for d in block_definitions(name) if d[0] <= last]
    assert defs[-1][0] == last, (
        f"{name} is redefined after {last} ({defs[-1][0]}) or it does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < last]
    assert earlier
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    return (
        [line[1:].strip() for line in diff if line[0] == "-"],
        [line[1:].strip() for line in diff if line[0] == "+"],
    )


def test_slice1_quote_build_changes_exactly_the_three_net_days_lines() -> None:
    removed, added = _changes("app.quote_build")
    assert len(removed) == len(added) == 3
    assert all("pol.net_days" in line for line in removed)
    assert all(NET_BY_KIND in line and "pol.net_days" not in line for line in added)
    # nothing else moved: each added line is the removed one with the single expression swapped
    assert [line.replace("pol.net_days", NET_BY_KIND) for line in removed] == added


def test_slice1_seed_changes_exactly_the_net_days_line() -> None:
    removed, added = _changes("app.operator_seed_quote_reference_data")
    assert removed == [
        "'repeat_advance_bps', 2500, 'net_days', 30, 'tax_mode', 'exclusive', 'rounding_mode', 'half_up', 'repeat_credit_limit_paise', 50000000,"
    ]
    assert added == [
        "'repeat_advance_bps', 2500, 'new_net_days', 30, 'repeat_net_days', 30, 'tax_mode', 'exclusive', 'rounding_mode', 'half_up', 'repeat_credit_limit_paise', 50000000,"
    ]


def test_slice1_policy_function_drops_only_the_named_lines() -> None:
    removed, added = _changes("app.quote_create_policy_version")
    assert set(removed) == {
        "v_ceiling bigint; v_fee bigint; v_free bigint; v_shiptax bigint; v_valid bigint; v_new bigint; v_rep bigint; v_net bigint; v_credit bigint;",
        "'new_advance_bps', 'repeat_advance_bps', 'net_days', 'tax_mode', 'rounding_mode', 'repeat_credit_limit_paise',",
        "v_shiptax := app.quote_int(p_policy, 'shipping_tax_bps', 0, 10000);",
        "v_net     := app.quote_int(p_policy, 'net_days', 0, 180);",
        "'validity_days', v_valid, 'new_advance_bps', v_new, 'repeat_advance_bps', v_rep, 'net_days', v_net, 'tax_mode', v_tax, 'rounding_mode', v_round,",
        "new_advance_bps, repeat_advance_bps, net_days, tax_mode, rounding_mode, repeat_credit_limit_paise, seller_state, required_inputs, content_sha256)",
        "(p_version_id, p_tenant, v_no, p_effective, v_ceiling, v_fee, v_free, v_shiptax, v_valid, v_new, v_rep, v_net, v_tax::public.quote_tax_mode,",
    }
    # the single net_days key is gone from the new definition; the two new ones and the GST keys are in
    text = "\n".join(added)
    assert "'net_days'" not in text.replace("'net_days', pol", "")
    for key in ("new_net_days", "repeat_net_days", "gst_rate_bps", "gst_effective_from"):
        assert key in text


# ---------------------------------------------------------------------------------------------- manual-price quote, slice 2: GST required, the manual branch of the approval
SLICE2 = "20261030090000_manual_price_slice2.sql"


def test_slice2_seed_adds_exactly_the_explicit_gst_rate() -> None:
    removed, added = _changes("app.operator_seed_quote_reference_data", SLICE2)
    assert removed == [
        "'repeat_advance_bps', 2500, 'new_net_days', 30, 'repeat_net_days', 30, 'tax_mode', 'exclusive', 'rounding_mode', 'half_up', 'repeat_credit_limit_paise', 50000000,"
    ]
    assert added == [
        "'repeat_advance_bps', 2500, 'new_net_days', 30, 'repeat_net_days', 30, 'gst_rate_bps', 500, 'tax_mode', 'exclusive', 'rounding_mode', 'half_up', 'repeat_credit_limit_paise', 50000000,"
    ]


def test_slice2_policy_function_only_makes_the_rate_required() -> None:
    removed, added = _changes("app.quote_create_policy_version", SLICE2)
    assert removed == [
        "-- GST for manual-price quotes (the price list keeps its own rate per item): a default rate and the date it applies from. Not given: 5 % from the version's own date.",
        "v_gst     := coalesce(app.quote_int(p_policy, 'gst_rate_bps', 0, 2800, false), 500);",
    ]
    assert added == [
        "-- GST for manual-price quotes (the price list keeps its own rate per item): the rate (required) and the date it applies from (not given: the version's own date).",
        "v_gst     := app.quote_int(p_policy, 'gst_rate_bps', 0, 2800);   -- a required choice: no default (slice 2)",
    ]


def test_slice2_error_helper_adds_exactly_one_code() -> None:
    removed, added = _changes("app.quote_error", SLICE2)
    assert removed == []
    assert added == ["when 'SM260' then 'a price can only be typed by a person'"]


def test_slice2_approval_keeps_the_list_path_and_adds_the_manual_branch() -> None:
    removed, added = _changes("public.approve_quote", SLICE2)
    # the list path is the same code: the only lines that go are the price-list staleness test (now only for the list kind) and the one build call (now inside the list
    # branch, with the same text); a declare line and the manual branch are added
    assert removed == [
        "or app.quote_active_price_version(z.tenant_id, v_today) is distinct from z.price_list_version_id",
        "v_build := app.quote_build(z.tenant_id, z.requirement_id, z.as_of, z.customer_kind::text, z.price_list_version_id, z.policy_version_id);",
    ]
    assert (
        "or (z.pricing_kind = 'list' and app.quote_active_price_version(z.tenant_id, v_today) is distinct from z.price_list_version_id)"
        in added
    )
    assert (
        "v_build := app.quote_build(z.tenant_id, z.requirement_id, z.as_of, z.customer_kind::text, z.price_list_version_id, z.policy_version_id);"
        in added
    ), "the list build call is unchanged"
    assert "v_lines jsonb;" in added and "if z.pricing_kind = 'manual' then" in added


# ---------------------------------------------------------------------------------------------- job AT: the outbox migration
# Migration 20261106090000 replaces four functions as whole copies: the two erasure functions (the person's and the company's messages and call requests are erased), today_summary (two more
# kinds of waiting item) and assistant_save_reply (two more source types). Last definition each; compared with the latest earlier one it may only ADD lines.
AT_COPIES = (
    "app.erase_contact",
    "app.erase_company",
    "public.today_summary",
    "public.assistant_save_reply",
)


@pytest.mark.parametrize("name", AT_COPIES)
def test_the_outbox_copy_is_the_last_definition_and_only_adds_lines(name: str) -> None:
    # job AS (below) copies three of them again, so this pins the outbox migration's copy as the last definition up to that migration
    defs = [d for d in definitions(name) if d[0] <= AT]
    assert defs[-1][0] == AT, (
        f"{name} is redefined after the outbox migration ({defs[-1][0]}) or the migration does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < AT]
    assert earlier
    kept = {line.strip() for line in defs[-1][1].split("\n")}
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    unexpected = [
        line for line in removed if line not in kept and line not in AT_CHANGED.get(name, set())
    ]
    assert not unexpected, (
        f"{name}: the outbox migration drops lines of {earlier[-1][0]}: {unexpected}"
    )


# lines of an earlier definition that the copy rewrites on purpose (the same statement, one more value)
AT_CHANGED: dict[str, set[str]] = {
    "public.assistant_save_reply": {
        "or not app.assistant_pairs_ok(coalesce(p_sources, '[]'::jsonb), array['quote', 'lead', 'enquiry', 'order', 'company', 'customer', 'price_item', 'followup_draft', 'reply_draft'])",
    },
}


# ---------------------------------------------------------------------------------------------- job AT, CI fix: the outbox clock seam
# Migration 20261107090000 replaces four outbox functions so that they read their clock through app.outbox_now() (a test pins it; at run time it is now()). It must be the LAST definition of each, and
# compared with the outbox migration's copy it may drop and add EXACTLY the lines below: the clock read, and the new row's created_at taken from the same instant.
AT_CLOCK = "20261107090000_at_outbox_clock.sql"
AT_CLOCK_CHANGED: dict[str, tuple[set[str], set[str]]] = {
    "public.outbox_submit": (
        {
            "v_now     timestamptz := now();",
            "disclosure_added, request_sha256, scheduled_for, created_by)",
            "p_model_flagged, p_uncertain, v_added, v_sha, v_sched, v_uid)",
        },
        {
            "v_now     timestamptz := app.outbox_now();",
            "disclosure_added, request_sha256, scheduled_for, created_by, created_at)",
            "p_model_flagged, p_uncertain, v_added, v_sha, v_sched, v_uid, v_now)",
        },
    ),
    "public.outbox_decide": (
        {"v_now  timestamptz := now();"},
        {"v_now  timestamptz := app.outbox_now();"},
    ),
    "public.outbox_claim_due": (
        {"v_now  timestamptz := now();"},
        {"v_now  timestamptz := app.outbox_now();"},
    ),
    "public.outbox_mark": (
        {
            "update public.outbox_messages set status = 'sent', sent_at = now(), adapter = p_adapter, adapter_message_id = p_adapter_message_id where id = m.id returning * into m;"
        },
        {
            "update public.outbox_messages set status = 'sent', sent_at = app.outbox_now(), adapter = p_adapter, adapter_message_id = p_adapter_message_id where id = m.id returning * into m;"
        },
    ),
}


@pytest.mark.parametrize("name", sorted(AT_CLOCK_CHANGED))
def test_the_outbox_clock_copy_is_the_last_definition_and_changes_exactly_the_clock_lines(
    name: str,
) -> None:
    # job AW (below) turns three of them into thin wrappers around cores, so this pins the clock migration's copy as the last definition up to that migration
    defs = [d for d in definitions(name) if d[0] <= AT_CLOCK]
    assert defs[-1][0] == AT_CLOCK, (
        f"{name} is redefined after the clock migration ({defs[-1][0]}): re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < AT_CLOCK]
    assert earlier and earlier[-1][0] == AT
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    dropped = {line[1:].strip() for line in diff if line[0] == "-"}
    added = {line[1:].strip() for line in diff if line[0] == "+"}
    want_dropped, want_added = AT_CLOCK_CHANGED[name]
    assert dropped == {w.strip() for w in want_dropped}, f"{name}: dropped {dropped}"
    assert added == {w.strip() for w in want_added}, f"{name}: added {added}"


def test_no_outbox_function_other_than_the_seam_reads_now_for_a_decision() -> None:
    """The decisions (submit, approve, claim) and the send time read app.outbox_now(); a bare now() in them would put the real clock back."""
    for name in AT_CLOCK_CHANGED:
        # the last definition of the function itself and (job AW) of the core that now holds its code
        last = [definitions(name)[-1][1]]
        if name in AW_CORES:
            last.append(definitions(AW_CORES[name])[-1][1])
        for body in last:
            code = "\n".join(
                line for line in body.split("\n") if not line.lstrip().startswith("--")
            )
            assert "now()" not in code.replace("app.outbox_now()", ""), name


# ---------------------------------------------------------------------------------------------- job AS: store visits
# Migration 20261108090000 copies three more functions whole: the two erasure functions (the store visits' purpose, note and cancellation reason are erased with the person or the company) and
# assistant_save_reply (a visit is a source and a draft the Main agent may save). Last definition each; compared with the outbox migration's copy it may only ADD lines, except the lines named here.
AS = "20261108090000_as_store_visits.sql"
AS_COPIES = ("app.erase_contact", "app.erase_company", "public.assistant_save_reply")
AS_CHANGED: dict[str, set[str]] = {
    "public.assistant_save_reply": {
        "or not app.assistant_pairs_ok(coalesce(p_sources, '[]'::jsonb), array['quote', 'lead', 'enquiry', 'order', 'company', 'customer', 'price_item', 'followup_draft', 'reply_draft', 'outbox_message', 'call_request'])",
        "or not app.assistant_pairs_ok(coalesce(p_drafts, '[]'::jsonb), array['quote', 'followup_draft', 'reply_draft', 'enquiry']) then",
    },
}


@pytest.mark.parametrize("name", AS_COPIES)
def test_the_store_visits_copy_is_the_last_definition_and_only_adds_lines(name: str) -> None:
    # job AY (tests/test_migration_copies_ay.py) adds one word to assistant_save_reply: this pins the store-visits copy as the last definition up to that migration
    defs = [d for d in definitions(name) if d[0] <= AS]
    assert defs[-1][0] == AS, (
        f"{name} is redefined after the store-visits migration ({defs[-1][0]}) or the migration does not define it: re-copy it from the latest definition"
    )
    earlier = [d for d in defs if d[0] < AS]
    assert earlier and earlier[-1][0] == AT
    kept = {line.strip() for line in defs[-1][1].split("\n")}
    removed = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(earlier[-1][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line.startswith("-") and not line.startswith("---")
    ]
    unexpected = [
        line for line in removed if line not in kept and line not in AS_CHANGED.get(name, set())
    ]
    assert not unexpected, (
        f"{name}: the store-visits migration drops lines of {earlier[-1][0]}: {unexpected}"
    )


def test_the_assistant_copy_adds_exactly_the_one_word_to_both_lists() -> None:
    defs = [d for d in definitions("public.assistant_save_reply") if d[0] in (AT, AS)]
    assert [d[0] for d in defs] == [AT, AS]
    diff = [
        line[1:].strip()
        for line in difflib.unified_diff(
            normalised(defs[0][1]), normalised(defs[1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    assert len(diff) == 4, diff
    added = " ".join(d for d in diff if "'store_visit'" in d)
    assert added.count("'store_visit'") == 2, (
        "the word is added to the sources list and to the drafts list"
    )


@pytest.mark.parametrize("name", ["app.erase_contact", "app.erase_company"])
def test_the_erasure_copies_erase_the_three_visit_columns(name: str) -> None:
    body = definitions(name)[-1][1]
    for column in ("purpose", "note", "cancel_reason"):
        assert f"'store_visits', '{column}'" in body, (name, column)


# ---------------------------------------------------------------------------------------------- job AW: the scheduler
# Migration 20261109090000 moves the code of three outbox functions into core functions (app.outbox_submit_core / outbox_claim_due_core / outbox_mark_core) that take no role decision, and makes the old
# public functions thin wrappers: the SAME role check as before, then the core. The scheduler's functions call the same cores, so a person's "dispatch now" and the worker run ONE code path.
# This pins that nothing else moved: each core is the clock migration's definition with EXACTLY the lines below dropped and added (the header, the caller's identity and the role check), and each
# wrapper still holds the original role check, word for word, and calls the core with every argument.
AW = "20261109090000_aw_scheduler.sql"
AW_CORES = {
    "public.outbox_submit": "app.outbox_submit_core",
    "public.outbox_claim_due": "app.outbox_claim_due_core",
    "public.outbox_mark": "app.outbox_mark_core",
}
AW_CORE_CHANGED: dict[str, tuple[set[str], set[str]]] = {
    "public.outbox_submit": (
        {
            "create or replace function public.outbox_submit(",
            "p_message_id uuid, p_tenant_id uuid, p_lead_id uuid, p_channel text, p_body text, p_language text, p_category text,",
            "security definer",
            "v_uid     uuid := auth.uid();",
            "if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then",
            "p_model_flagged, p_uncertain, v_added, v_sha, v_sched, v_uid, v_now)",
        },
        {
            "create or replace function app.outbox_submit_core(",
            "p_actor uuid, p_message_id uuid, p_tenant_id uuid, p_lead_id uuid, p_channel text, p_body text, p_language text, p_category text,",
            "if p_actor is null or p_tenant_id is null then",
            "p_model_flagged, p_uncertain, v_added, v_sha, v_sched, p_actor, v_now)",
        },
    ),
    "public.outbox_claim_due": (
        {
            "create or replace function public.outbox_claim_due(p_tenant_id uuid, p_limit integer default 20) returns jsonb",
            "security definer",
            "v_uid  uuid := auth.uid();",
            "if v_uid is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then",
            "perform app.outbox_error('deny');",
            "end if;",
        },
        {
            "create or replace function app.outbox_claim_due_core(p_tenant_id uuid, p_limit integer) returns jsonb"
        },
    ),
    "public.outbox_mark": (
        {
            "create or replace function public.outbox_mark(",
            "security definer",
            "v_uid uuid := auth.uid();",
            "if v_uid is null or p_tenant_id is null or p_message_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin']::public.app_role[]) then",
        },
        {
            "create or replace function app.outbox_mark_core(",
            "if p_tenant_id is null or p_message_id is null then",
        },
    ),
}


@pytest.mark.parametrize("name", sorted(AW_CORE_CHANGED))
def test_the_outbox_core_is_the_clock_definition_with_exactly_the_role_lines_changed(
    name: str,
) -> None:
    before = [d for d in definitions(name) if d[0] == AT_CLOCK]
    assert len(before) == 1
    core = [d for d in definitions(AW_CORES[name]) if d[0] <= AW]  # job AY replaces the cores again (test_migration_copies_ay.py)
    assert len(core) == 1 and core[0][0] == AW, (
        "the core is defined once, in the scheduler migration"
    )
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(before[0][1]), normalised(core[0][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    dropped = {line[1:].strip() for line in diff if line[0] == "-"}
    added = {line[1:].strip() for line in diff if line[0] == "+"}
    want_dropped, want_added = AW_CORE_CHANGED[name]
    assert dropped == {w.strip() for w in want_dropped}, f"{name}: dropped {dropped}"
    assert added == {w.strip() for w in want_added}, f"{name}: added {added}"


WRAPPER_ROLE_LINE = {
    "public.outbox_submit": "array['owner', 'admin', 'sales']",
    "public.outbox_claim_due": "array['owner', 'admin']",
    "public.outbox_mark": "array['owner', 'admin']",
}


@pytest.mark.parametrize("name", sorted(AW_CORES))
def test_the_outbox_wrapper_keeps_its_role_check_and_calls_the_core(name: str) -> None:
    defs = [d for d in definitions(name) if d[0] <= AW]  # job AY replaces two of the wrappers (test_migration_copies_ay.py)
    assert defs[-1][0] == AW, f"{name} is redefined after the scheduler migration ({defs[-1][0]})"
    body = defs[-1][1]
    assert "security definer" in body and "set search_path = ''" in body
    checks = [line.strip() for line in body.split("\n") if "app.has_tenant_role" in line]
    assert (
        len(checks) == 1 and "v_uid is null" in checks[0] and WRAPPER_ROLE_LINE[name] in checks[0]
    ), checks
    assert f"return {AW_CORES[name]}(" in body
    # same signature as the clock migration's function (so its grants and every caller still apply)
    clock = [d for d in defs if d[0] == AT_CLOCK][0][1]

    def head(text: str) -> str:
        return " ".join(text.split("as $$")[0].split())

    assert head(body) == head(clock)


# ---------------------------------------------------------------------------------------------- 23 Dec 2026: a price list and a pick keep the product's own unit
OWN_UNITS = "20261231998790_price_list_own_units.sql"
OWN_UNITS_CHANGED = {
    "app.quote_create_price_version": (
        "if v_unit <> all (array['piece', 'set']) then",
        "if not exists (select 1 from packs.units u where u.code = v_unit) then",
    ),
    "public.pick_requirement_line_product": (
        "or p_sale_unit is null or p_sale_unit <> all (array['piece', 'set']) or p_source is null or p_source <> all (array['manual', 'mapper_suggestion'])",
        "or p_sale_unit is null or not exists (select 1 from packs.units u where u.code = p_sale_unit) or p_source is null or p_source <> all (array['manual', 'mapper_suggestion'])",
    ),
}


@pytest.mark.parametrize("name", sorted(OWN_UNITS_CHANGED))
def test_the_own_units_copy_is_the_last_definition_and_changes_one_line(name: str) -> None:
    defs = block_definitions(name)
    assert defs[-1][0] == OWN_UNITS, f"{name} is redefined after {OWN_UNITS}: re-copy it"
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(defs[-2][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    old, new = OWN_UNITS_CHANGED[name]
    assert [(line[0], line[1:].strip()) for line in diff] == [("-", old), ("+", new)]


# ------------------------------ 23 Dec 2026: an area line's quantity in units, not in hundredths
REPORT_QUANTITY = "20261231998795_report_quantity_by_area.sql"


def test_the_report_quantity_copy_is_the_last_definition_and_changes_one_line() -> None:
    defs = block_definitions("public.construction_report")
    assert defs[-1][0] == REPORT_QUANTITY, f"redefined after {REPORT_QUANTITY}: re-copy it"
    diff = [
        line
        for line in difflib.unified_diff(
            normalised(defs[-2][1]), normalised(defs[-1][1]), lineterm="", n=0
        )
        if line[:1] in "+-" and not line.startswith(("---", "+++"))
    ]
    assert [line[0] for line in diff] == ["-", "+"]
    raw = "sum(l.billed_quantity) as qty"
    counted = (
        "trim_scale(sum(case when l.mode = 'area' and l.sold_per <> 'piece' "
        "then l.billed_quantity / 100.0 else l.billed_quantity end)) as qty"
    )
    assert diff[0][1:].replace(raw, counted) == diff[1][1:] and raw in diff[0]
