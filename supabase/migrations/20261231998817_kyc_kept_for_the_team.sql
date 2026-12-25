-- A number verification that needs a person is kept until a person has looked (25 Dec 2026). The screen says "Our team has been told; your details are kept", but nobody was told, and the worker's next pass gave the first month back and
-- removed the shop's verification (state `stuck`) a minute later. A verification that was sent in (`submitted`) went the same way after 14 days.
--   * THE MONEY, one rule: a first month held for 14 days without a verified business goes back, whatever the state. `stuck` no longer sends it back at once: the shop goes on with it when the team has helped, and may stop (and get it back) any day.
--   * THE VERIFICATION: the 14 days forget one that was begun and left (`created`, `in_progress`), as before. One that is `stuck` or `submitted` stays (without the held money: the app holds it again before the first number is bought).
--   * NO FREE NUMBER: number_claim_begin charged nothing whenever a shop had no number, trusting that a month was held. It now charges nothing only while one IS held (or the shop is billing-exempt); a month that went back, that was used up by a
--     number which is gone, or that was never held is charged like a further number's, and given back in the same way when the claim fails.
--   * THE CLIENT AT VOICELINK is not deleted any more: scheduler_line_reserves_due answers client_id null, so the worker of today deletes nothing either. Their delete is a soft one, and login name and e-mail are unique: a deleted client could block
--     the shop's next start. The new API finds the client again by its login name.
--   * THE TEAM: an alert in the staff console while a verification is stuck (kind `kyc_pending`, which every API version knows; counts and VoiceLink client ids only), and the shops that got stuck in the last 3 days for the worker's e-mail to the staff
--     owners (scheduler_staff_notice_due gains `kyc_stuck_ids`; the mail holds the count only).
--   * AN APPROVAL IS NOT MISSED: the worker asks VoiceLink also about a verification that is stuck because its final submit was refused (reasons submit_refused, photo_sent), after all the others, so it never takes their place. When VoiceLink has
--     approved it, business_client_mark_verified (as it is) makes it verified, and the alert goes with the state. pan_already_used is not asked: a person must look at it.
-- Functions only: no table, no column, no grant and no row changes. The API and worker before this one work with it. Way back: scheduler_line_reserves_due and scheduler_line_reserve_refund as 20261231998806 and 20261231992650 leave them, business_client_pending as 20261231991900 leaves it,
-- and the three replacements below turned around.

-- patched-in-place-ok: public.scheduler_line_reserves_due (written from 20261231992650 with the whole patch of 20261231998806, the only one: conditions before the limit, the wait after a failure, the order; changed on purpose: no `or c.state = 'stuck'`, client_id null)
create or replace function public.scheduler_line_reserves_due(p_limit integer default 50) returns jsonb
language plpgsql stable security definer set search_path = '' as
$$
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('tenant_id', x.tenant_id, 'client_id', null) order by x.due_at)
                     from (select r.tenant_id, r.due_at from telephony.line_reserves r left join telephony.business_clients c on c.tenant_id = r.tenant_id
                            where r.state = 'held' and (c.state is null or c.state <> 'verified') and r.due_at < app.outbox_now()
                              and not exists (select 1 from workspace.claim_waits q where q.kind = 'line_refund' and q.ref = r.tenant_id and q.next_at > app.outbox_now())   -- failed a moment ago: not before its time
                            order by r.due_at, r.tenant_id limit least(greatest(coalesce(p_limit, 50), 1), 200)) x), '[]'::jsonb);
end $$;

create or replace function public.scheduler_line_reserve_refund(p_tenant_id uuid, p_reason text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare ok boolean;
begin
  if not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_reason is null or p_reason !~ '^[a-z][a-z_]{1,40}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  ok := app.line_reserve_refund(p_tenant_id, p_reason);
  delete from telephony.business_clients where tenant_id = p_tenant_id and state in ('created', 'in_progress');
  return jsonb_build_object('refunded', ok);
end $$;

create or replace function public.business_client_pending(p_limit integer default 50) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  perform ops.system_only();
  return coalesce((select jsonb_agg(jsonb_build_object('tenant_id', b.tenant_id, 'client_id', b.client_id) order by b.state = 'stuck', b.updated_at)
                     from (select * from telephony.business_clients x
                            where (x.state in ('created', 'in_progress', 'submitted') or (x.state = 'stuck' and x.reason in ('submit_refused', 'photo_sent'))) and x.updated_at > now() - interval '60 days'
                            order by x.state = 'stuck', x.updated_at limit least(greatest(coalesce(p_limit, 50), 1), 200)) b), '[]'::jsonb);
end $$;

-- the staff alert
do $patch$
declare
  v_def text := pg_get_functiondef('admin.computed_alerts(text)'::regprocedure);
  v_old text := E'\n  ) x\n$function$';
  v_new text := E'\n    union all\n'
    || E'    select 12, jsonb_build_object(''id'', md5(''kyc_stuck'')::uuid, ''kind'', ''kyc_pending'', ''severity'', ''over'', ''title'', ''A business cannot finish its phone verification'',\n'
    || E'             ''detail'', k.n || '' business(es) are stuck and were told that our team looks at it (VoiceLink client '' || k.ids || ''). Check the client in the VoiceLink portal, then set the verification back on the business''''s page.'',\n'
    || E'             ''created_at'', k.since, ''acknowledged'', false)\n'
    || E'      from (select count(*) as n, max(b.updated_at) as since, array_to_string((array_agg(b.client_id order by b.updated_at desc))[1:5], '', '') as ids from telephony.business_clients b where b.state = ''stuck'') k\n'
    || E'     where p_role in (''owner'', ''support'') and k.n > 0\n  ) x\n$function$';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'computed_alerts has changed: the stuck verification alert no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;

-- the e-mail to the staff owners
do $patch$
declare
  v_def text := pg_get_functiondef('public.scheduler_staff_notice_due()'::regprocedure);
  v_old text := E'  return jsonb_build_object(\n';
  v_new text := E'  return jsonb_build_object(\n    ''kyc_stuck_ids'', coalesce((select jsonb_agg(k.tenant_id order by k.tenant_id) from (select b.tenant_id from telephony.business_clients b where b.state = ''stuck'' and b.updated_at > now() - interval ''3 days'' order by b.updated_at desc limit 200) k), ''[]''::jsonb),\n';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'scheduler_staff_notice_due has changed: the stuck verifications no longer fit';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;

-- the first number costs nothing at the claim only while its month is held
do $patch$
declare
  v_def text := pg_get_functiondef('public.number_claim_begin(uuid,text,text)'::regprocedure);
  v_old text := E'  if v_have = 0 or exists (select 1 from public.tenants t';
  v_new text := E'  if (v_have = 0 and exists (select 1 from telephony.line_reserves l where l.tenant_id = p_tenant_id and l.state = ''held'' and l.amount_paise > 0)) or exists (select 1 from public.tenants t';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'number_claim_begin has changed: the charge without a held month no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;
