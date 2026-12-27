-- Fix of 20261231998857 (27 Dec 2026): its guard in public.appointment_book_choice named the outbox table `m`, which is also a variable of that function (the visit that is moved), so every choice
-- failed with 42702 (ambiguous column). The guard now names the table `om`; what it checks is unchanged. 998857 itself is not edited: it was pushed to the shared remote (the migrations rule).
-- 998856, 998857 and 998858 always go together, in this order: 998857 must NEVER be applied without this file (every choice by number would fail).
-- WAY BACK: this file only renames an alias; going back means going back over 998857 as well (its header).

set local lock_timeout = '5s';

do $patch$
declare
  v_def text := pg_get_functiondef('public.appointment_book_choice(uuid, uuid, integer, uuid, integer)'::regprocedure);
  v_old constant text := $a$  if exists (select 1 from public.outbox_messages m where m.tenant_id = p_tenant_id and m.lead_id = p_lead_id and m.status in ('queued', 'needs_approval', 'sent')
                and m.created_at > o.created_at + interval '2 minutes' and m.created_at <= v_now)$a$;
  v_new constant text := $b$  if exists (select 1 from public.outbox_messages om where om.tenant_id = p_tenant_id and om.lead_id = p_lead_id and om.status in ('queued', 'needs_approval', 'sent')
                and om.created_at > o.created_at + interval '2 minutes' and om.created_at <= v_now)$b$;
begin
  if char_length(v_def) - char_length(replace(v_def, v_old, '')) <> char_length(v_old) then
    raise exception 'visit number day fix: public.appointment_book_choice is not the one this migration was written for';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;
