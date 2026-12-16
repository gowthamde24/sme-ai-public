-- 16 Dec 2026 (owner: customers are handled in the console, never in the terminal; planner's audit item 3): the staff side of PRIVACY REQUESTS and GRIEVANCES. Until now a request a person made to US (the public grievance form, kinds access,
-- correction, erasure, withdraw consent, complaint, other; 30 days to answer) could only be read and closed with SQL by the operator, and a waitlist person's erasure was one operator statement. This adds, for staff only:
--   * public.admin_privacy_queue(limit): ONE read for the console: the open public grievances (reference, kind, status, due date, DAYS LEFT, negative = overdue; no name, no contact, no text), the workspaces' own grievances for oversight
--     (no subject, no text), and the platform's other privacy queues (account and workspace deletions with their waiting period, data exports, erasure requests) with counts. Owner, support.
--   * public.admin_privacy_grievances(status, after, limit): the open public grievances as a page (open | overdue | all; no name, no contact, no text), oldest answer date first.
--   * public.admin_public_grievance_get(id): ONE request for the console's detail view with the name and the contact MASKED and the staff log of that case; the read is logged (privacy_read). Owner, support.
--   * public.admin_public_grievance_open(id, reason): the full request (name, contact, text) for ONE case, after a reason in words; every open is in the staff log (action privacy_read). Owner, support.
--   * public.admin_public_grievance_status(id, status, note): acknowledged, in_progress, resolved or rejected, with the same order of steps as a workspace's own grievances, a note in words to close; staff log (privacy_update). Owner, support.
--   * public.admin_waitlist_remove(contact, reason): erases the waitlist entry of a person who asked (kind erasure), the same keys as the operator statement app.operator_delete_waitlist_entry, counted in privacy.waitlist_removals, a reason, the
--     staff log (waitlist_remove). OWNER staff only, with the per-action step-up when the owner has it switched on (admin.second_confirm).
-- NOT here, on purpose: the deletion of an ACCOUNT or WORKSPACE keeps its own waiting period and its own worker (nothing is executed early from the console); a customer's export is the customer's own download; a workspace's own grievances are answered by
-- that workspace's Owner (they are the data fiduciary for their customers). Additive. Way back: drop the four functions; the audit constraint keeps three extra words, harmless.

do $do$
declare v_def text; v_name text;
begin
  select c.conname, pg_get_constraintdef(c.oid) into strict v_name, v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%analysis%';
  if position('privacy_read' in v_def) > 0 then
    return;
  end if;
  execute format('alter table admin.audit drop constraint %I', v_name);
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''analysis''::text', '''analysis''::text, ''privacy_read''::text, ''privacy_update''::text, ''waitlist_remove''::text');
end $do$;

create function app.privacy_days_left(p_due timestamptz) returns integer language sql stable set search_path = '' as
$$ select ((p_due at time zone 'Asia/Kolkata')::date - (app.outbox_now() at time zone 'Asia/Kolkata')::date) $$;
revoke all on function app.privacy_days_left(timestamptz) from public;

create function public.admin_privacy_queue(p_limit integer default 100) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_limit is null or p_limit not between 1 and 200 then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  return jsonb_build_object(
    'grievances', coalesce((select jsonb_agg(jsonb_build_object('id', g.id, 'reference', g.reference, 'kind', g.kind, 'status', g.status, 'language', g.language, 'received_at', g.received_at, 'due_at', g.due_at,
                                                               'days_left', app.privacy_days_left(g.due_at), 'overdue', app.privacy_days_left(g.due_at) < 0) order by g.due_at, g.id)
                              from (select * from privacy.public_grievances x where x.status not in ('resolved', 'rejected') order by x.due_at, x.id limit p_limit) g), '[]'::jsonb),
    'workspace_grievances', coalesce((select jsonb_agg(jsonb_build_object('id', g.id, 'tenant_id', g.tenant_id, 'business_name', t.name, 'kind', g.kind, 'status', g.status, 'received_at', g.received_at, 'due_at', g.due_at,
                                                                           'days_left', app.privacy_days_left(g.due_at), 'overdue', app.privacy_days_left(g.due_at) < 0) order by g.due_at, g.id)
                                       from (select * from privacy.grievances x where x.status not in ('resolved', 'rejected') order by x.due_at, x.id limit p_limit) g join public.tenants t on t.id = g.tenant_id), '[]'::jsonb),
    'deletions', coalesce((select jsonb_agg(jsonb_build_object('id', d.id, 'kind', d.kind, 'status', d.status, 'tenant_id', d.tenant_id, 'business_name', t.name, 'requested_at', d.requested_at, 'execute_after', d.execute_after,
                                                              'days_left', app.privacy_days_left(d.execute_after), 'blocked_reason', d.blocked_reason) order by d.execute_after, d.id)
                             from (select * from privacy.deletion_requests x where x.status in ('scheduled', 'blocked') order by x.execute_after, x.id limit p_limit) d left join public.tenants t on t.id = d.tenant_id), '[]'::jsonb),
    'exports', coalesce((select jsonb_agg(jsonb_build_object('id', e.id, 'scope', e.scope, 'status', e.status, 'tenant_id', e.tenant_id, 'requested_at', e.requested_at) order by e.requested_at, e.id)
                           from (select * from privacy.data_exports x where x.status in ('queued', 'running') order by x.requested_at, x.id limit p_limit) e), '[]'::jsonb),
    'erasures', coalesce((select jsonb_agg(jsonb_build_object('id', r.id, 'scope', r.scope::text, 'status', r.status::text, 'tenant_id', r.tenant_id, 'business_name', t.name, 'requested_at', r.created_at, 'execute_after', r.execute_after) order by r.created_at, r.id)
                            from (select * from public.erasure_requests x where x.status in ('pending', 'executing') order by x.created_at, x.id limit p_limit) r join public.tenants t on t.id = r.tenant_id), '[]'::jsonb),
    'counts', jsonb_build_object(
      'grievances_open', (select count(*) from privacy.public_grievances x where x.status not in ('resolved', 'rejected')),
      'grievances_overdue', (select count(*) from privacy.public_grievances x where x.status not in ('resolved', 'rejected') and app.privacy_days_left(x.due_at) < 0),
      'workspace_grievances_open', (select count(*) from privacy.grievances x where x.status not in ('resolved', 'rejected')),
      'deletions_waiting', (select count(*) from privacy.deletion_requests x where x.status in ('scheduled', 'blocked')),
      'exports_running', (select count(*) from privacy.data_exports x where x.status in ('queued', 'running')),
      'erasures_open', (select count(*) from public.erasure_requests x where x.status in ('pending', 'executing'))));
end $$;


create function public.admin_privacy_grievances(p_status text default 'open', p_after_due timestamptz default null, p_after_id uuid default null, p_limit integer default 50) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
declare v_staff admin.staff; v_all jsonb; v_n integer; v_items jsonb; v_last jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_status is null or p_status not in ('open', 'overdue', 'all') or p_limit is null or p_limit not between 1 and 100 or (p_after_due is null) <> (p_after_id is null) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select coalesce(jsonb_agg(jsonb_build_object('id', g.id, 'reference', g.reference, 'kind', g.kind, 'status', g.status, 'language', g.language, 'received_at', g.received_at, 'due_at', g.due_at,
                                               'days_left', app.privacy_days_left(g.due_at), 'overdue', g.status not in ('resolved', 'rejected') and app.privacy_days_left(g.due_at) < 0) order by g.due_at, g.id), '[]'::jsonb)
    into v_all
    from (select * from privacy.public_grievances x
           where (p_status = 'all' or x.status not in ('resolved', 'rejected'))
             and (p_status <> 'overdue' or app.privacy_days_left(x.due_at) < 0)
             and (p_after_due is null or (x.due_at, x.id) > (p_after_due, p_after_id))
           order by x.due_at, x.id limit p_limit + 1) g;
  v_n := jsonb_array_length(v_all);
  select coalesce(jsonb_agg(e order by o), '[]'::jsonb) into v_items from jsonb_array_elements(v_all) with ordinality t(e, o) where o <= p_limit;
  v_last := case when v_n > p_limit then v_all -> (p_limit - 1) else null end;
  return jsonb_build_object('items', v_items, 'next', case when v_last is null then null else jsonb_build_object('after_due', v_last ->> 'due_at', 'after_id', v_last ->> 'id') end);
end $$;

create function public.admin_public_grievance_get(p_id uuid) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; g privacy.public_grievances;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  select * into g from privacy.public_grievances x where x.id = p_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'privacy_read', null, null, 'privacy_request', null, null, g.reference, false);
  return jsonb_build_object('id', g.id, 'reference', g.reference, 'name', admin.mask_name(g.name),
                            'contact', case when position('@' in g.contact) > 0 then left(g.contact, 1) || '•••' || substr(g.contact, position('@' in g.contact)) else admin.mask_phone(g.contact) end,
                            'kind', g.kind, 'details', g.details, 'language', g.language, 'status', g.status, 'received_at', g.received_at, 'due_at', g.due_at, 'days_left', app.privacy_days_left(g.due_at),
                            'overdue', g.status not in ('resolved', 'rejected') and app.privacy_days_left(g.due_at) < 0, 'closed_at', g.closed_at, 'resolution_note', g.resolution_note,
                            'events', coalesce((select jsonb_agg(jsonb_build_object('at', a.at, 'kind', case a.action when 'privacy_read' then 'opened' else 'status' end,
                                                                                    'note', case when a.action = 'privacy_update' then a.reason_text else null end) order by a.at desc)
                                                  from (select * from admin.audit x where x.target_id = g.reference and x.action in ('privacy_read', 'privacy_update') order by x.at desc limit 50) a), '[]'::jsonb));
end $$;

create function public.admin_public_grievance_open(p_id uuid, p_reason_text text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; v_reason text := nullif(btrim(coalesce(p_reason_text, '')), ''); g privacy.public_grievances;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if v_reason is null or char_length(v_reason) not between 3 and 300 or not app.text_is_clean(v_reason) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  select * into g from privacy.public_grievances x where x.id = p_id;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  perform admin.log(v_staff.user_id, 'privacy_read', null, null, 'privacy_request', v_reason, null, g.reference, false);
  return jsonb_build_object('id', g.id, 'reference', g.reference, 'name', g.name, 'contact', g.contact, 'kind', g.kind, 'details', g.details, 'language', g.language, 'status', g.status,
                            'received_at', g.received_at, 'due_at', g.due_at, 'days_left', app.privacy_days_left(g.due_at), 'overdue', g.status not in ('resolved', 'rejected') and app.privacy_days_left(g.due_at) < 0,
                            'closed_at', g.closed_at, 'resolution_note', g.resolution_note);
end $$;

create function public.admin_public_grievance_status(p_id uuid, p_status text, p_note text default null) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare v_staff admin.staff; g privacy.public_grievances; v_now timestamptz := app.outbox_now(); v_note text := nullif(btrim(coalesce(p_note, '')), '');
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  if p_status is null or p_status not in ('acknowledged', 'in_progress', 'resolved', 'rejected') or (v_note is not null and char_length(v_note) not between 3 and 300)
     or (p_status in ('resolved', 'rejected') and v_note is null) or (v_note is not null and not app.text_is_clean(v_note)) then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select * into g from privacy.public_grievances x where x.id = p_id for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  if g.status = p_status and p_status not in ('resolved', 'rejected') then
    return jsonb_build_object('id', g.id, 'reference', g.reference, 'status', g.status, 'due_at', g.due_at, 'days_left', app.privacy_days_left(g.due_at), 'changed', false);
  end if;
  if g.status in ('resolved', 'rejected') or (g.status = 'acknowledged' and p_status = 'acknowledged') or (g.status = 'in_progress' and p_status = 'acknowledged') then
    raise exception 'that step is not possible from here' using errcode = 'SM950';
  end if;
  update privacy.public_grievances
     set status = p_status,
         closed_at = case when p_status in ('resolved', 'rejected') then v_now else null end,
         resolution_note = case when p_status in ('resolved', 'rejected') then v_note else resolution_note end
   where id = g.id returning * into g;
  perform admin.log(v_staff.user_id, 'privacy_update', null, null, 'privacy_request', coalesce(v_note, p_status), null, g.reference, false);
  return jsonb_build_object('id', g.id, 'reference', g.reference, 'status', g.status, 'due_at', g.due_at, 'days_left', app.privacy_days_left(g.due_at), 'closed_at', g.closed_at, 'changed', true);
end $$;

create function public.admin_waitlist_remove(p_contact text, p_reason_text text) returns jsonb language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff; v_reason text := nullif(btrim(coalesce(p_reason_text, '')), '');
  v_email text := nullif(lower(btrim(coalesce(p_contact, ''))), '');
  v_digits text := regexp_replace(coalesce(p_contact, ''), '[^0-9]', '', 'g');
  v_phone text := case when v_digits = '' then null else (case when btrim(coalesce(p_contact, '')) like '+%' then '+' else '' end) || v_digits end;
  v_n integer;
begin
  v_staff := admin.staff_check(array['owner']);
  if v_email is null or char_length(v_email) > 200 or v_reason is null or char_length(v_reason) not between 3 and 300 or not app.text_is_clean(v_reason) then
    raise exception 'a contact and a reason are required' using errcode = 'SM946';
  end if;
  perform admin.second_confirm();
  delete from privacy.waitlist_entries w where w.contact_key = v_email or (v_phone is not null and (w.contact_key = v_phone or w.contact_key = '+' || v_digits or w.contact_key = v_digits));
  get diagnostics v_n = row_count;
  insert into privacy.waitlist_removals (entries) values (v_n);
  perform admin.log(v_staff.user_id, 'waitlist_remove', null, null, 'privacy_request', v_reason, null, null, false);   -- THAT it happened and why, never who
  return jsonb_build_object('removed', v_n);
end $$;

revoke all on function public.admin_privacy_queue(integer), public.admin_privacy_grievances(text, timestamptz, uuid, integer), public.admin_public_grievance_get(uuid), public.admin_public_grievance_open(uuid, text), public.admin_public_grievance_status(uuid, text, text), public.admin_waitlist_remove(text, text) from public, anon;
grant execute on function public.admin_privacy_queue(integer), public.admin_privacy_grievances(text, timestamptz, uuid, integer), public.admin_public_grievance_get(uuid), public.admin_public_grievance_open(uuid, text), public.admin_public_grievance_status(uuid, text, text), public.admin_waitlist_remove(text, text) to authenticated;
