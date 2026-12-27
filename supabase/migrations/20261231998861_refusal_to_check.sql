-- "Did they ask not to be called?" (27 Dec 2026). A call in which that is NOT sure used to put the number on the do-not-call list, and lost its summary and visit. Now it ends as every other call, with one more thing to check for the
-- team (`captured.do_not_call`, written only by the phone server; the call stays on Today through `follow_up`), and until somebody marks that call as done no automatic call goes to the number. WhatsApp is not touched: this is not the
-- do-not-call list, and public.suppression_exit_check (calls AND messages) stays exactly as it is.
--   * app.refusal_to_check(tenant, number): is there such a call, not marked as done? By the number kept for the call back (up to 14 days) or by the person the call is tied to (for as long as it is open).
--   * public.call_facts (every automatic call): `can_contact` is false then, so the gate says `no_consent`. app.return_call_why (the one call back after a hang-up): 'stopped'.
-- Additive; an API from before it writes such calls onto the list, as before. Each patch refuses to run when the text is not the one it expects.
-- WAY BACK (a new migration): replace the two inserted texts (v_new) with the old ones (v_old), then drop app.refusal_to_check and the index.
set local lock_timeout = '5s';

create index phone_calls_refusal_to_check_idx on public.phone_calls (tenant_id) where handled_at is null and captured ? 'do_not_call';

create function app.refusal_to_check(p_tenant uuid, p_phone text) returns boolean
language sql stable security definer set search_path = '' as
$$
  select app.phone_norm(p_phone) is not null and exists (
    select 1 from public.phone_calls c
     where c.tenant_id = p_tenant and c.handled_at is null and c.captured ? 'do_not_call' and not coalesce(c.simulated, false) and coalesce(c.category, '') <> 'do_not_call'
       and (exists (select 1 from public.contacts k where k.tenant_id = p_tenant and k.id = c.contact_id and k.phone is not null and app.phone_norm(k.phone) = app.phone_norm(p_phone))
            or exists (select 1 from public.call_back_numbers n where n.tenant_id = p_tenant and n.call_id = c.id and n.caller_phone is not null and app.phone_norm(n.caller_phone) = app.phone_norm(p_phone))))
$$;
comment on function app.refusal_to_check(uuid, text) is 'An open call of this number in which the person perhaps asked not to be called: no automatic call until somebody has marked it as done.';
revoke all on function app.refusal_to_check(uuid, text) from public, anon, authenticated, service_role;

do $patch$
declare
  r     record;
  v_def text;
begin
  for r in select * from (values
    ('public.call_facts(uuid,uuid,text)'::regprocedure,
     $a$'can_contact', coalesce(v_contact.id is not null and $a$,
     $b$'can_contact', coalesce(v_contact.id is not null and not app.refusal_to_check(p_tenant_id, p_number) and $b$),
    ('app.return_call_why(uuid,uuid,text,jsonb,jsonb)'::regprocedure,
     $a$if n.on_do_not_call or app.lead_keys_blocked(p_tenant, p_keys, p_also)$a$,
     $b$if n.on_do_not_call or app.refusal_to_check(p_tenant, p_phone) or app.lead_keys_blocked(p_tenant, p_keys, p_also)$b$)) as t(f, v_old, v_new)
  loop
    v_def := pg_get_functiondef(r.f);
    if (length(v_def) - length(replace(v_def, r.v_old, ''))) <> length(r.v_old) then
      raise exception '% does not read as this migration expects', r.f;
    end if;
    execute replace(v_def, r.v_old, r.v_new);
  end loop;
end
$patch$;
