-- "What it may do on its own" as ONE setting (3 Dec 2026; docs/contracts/assistant-autonomy.md). Two stored settings sit behind three plain choices:
--   A = workspace.auto_reply.enabled      (automatic WhatsApp replies; before: `public.auto_reply_set`, Owner + second factor)
--   B = assistant_settings.may_book_visits (the assistant books a visit by itself, on calls AND on WhatsApp; before: only the full save of the assistant settings could turn it back on, `limits_tighten` can only turn it off)
-- `assistant_autonomy_get` reads both and says the level ONLY when they match exactly one of the three (otherwise 'custom'): ask_all = A off and B off; routine = A on and B off; routine_and_visits = A on and B on.
-- `assistant_autonomy_set` (Owner, second factor) writes BOTH in one transaction, loosening and tightening alike, and writes ONE audit entry; the same level again changes and audits nothing. Nothing else of the assistant settings is touched.
-- No assistant_settings row yet: reading says book_visits false and saved false; setting answers {ok: false, reason: 'not_saved'} and writes nothing (the row has not-null fields: save the assistant first). Additive: two new functions.
create function app.assistant_autonomy_json(p_tenant uuid) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'level', case when a.v and not coalesce(s.b, false) then 'routine' when a.v and coalesce(s.b, false) then 'routine_and_visits' when not a.v and not coalesce(s.b, false) then 'ask_all' else 'custom' end,
    'auto_reply', a.v, 'book_visits', coalesce(s.b, false), 'saved', s.b is not null)
    from (select coalesce((select r.enabled from workspace.auto_reply r where r.workspace_id = p_tenant), false) as v) a,
         (select (select x.may_book_visits from public.assistant_settings x where x.tenant_id = p_tenant) as b) s
$$;
revoke all on function app.assistant_autonomy_json(uuid) from public, anon, authenticated, service_role;

create function public.assistant_autonomy_get(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.workspace_error('deny');
  end if;
  return app.assistant_autonomy_json(p_tenant_id);
end;
$$;
revoke all on function public.assistant_autonomy_get(uuid) from public, anon;
grant execute on function public.assistant_autonomy_get(uuid) to authenticated;

create function public.assistant_autonomy_set(p_tenant_id uuid, p_level text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_old  jsonb;
  v_new  jsonb;
  v_a    boolean;
  v_b    boolean;
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner']::public.app_role[]) then
    perform app.workspace_error('deny');
  end if;
  perform app.require_aal2();
  if p_level is null or p_level not in ('ask_all', 'routine', 'routine_and_visits') then
    perform app.workspace_error('invalid');
  end if;
  perform 1 from public.assistant_settings s where s.tenant_id = p_tenant_id for update;
  if not found then
    return jsonb_build_object('ok', false, 'reason', 'not_saved');
  end if;
  v_old := app.assistant_autonomy_json(p_tenant_id);
  v_a := p_level <> 'ask_all';
  v_b := p_level = 'routine_and_visits';
  if (v_old ->> 'auto_reply')::boolean is distinct from v_a then
    insert into workspace.auto_reply as a (workspace_id, enabled, changed_by, changed_at) values (p_tenant_id, v_a, auth.uid(), now())
    on conflict (workspace_id) do update set enabled = excluded.enabled, changed_by = excluded.changed_by, changed_at = excluded.changed_at;
  end if;
  if (v_old ->> 'book_visits')::boolean is distinct from v_b then
    perform set_config('app.assistant_edit', 'on', true);
    update public.assistant_settings s set may_book_visits = v_b, updated_by = auth.uid(), updated_at = now() where s.tenant_id = p_tenant_id;
    perform set_config('app.assistant_edit', '', true);
  end if;
  v_new := app.assistant_autonomy_json(p_tenant_id);
  if v_new is distinct from v_old then
    perform app.write_audit_event(p_tenant_id, 'assistant.autonomy_changed', 'workspace', p_tenant_id,
      jsonb_build_object('level', v_old -> 'level', 'auto_reply', v_old -> 'auto_reply', 'book_visits', v_old -> 'book_visits'),
      jsonb_build_object('level', v_new -> 'level', 'auto_reply', v_new -> 'auto_reply', 'book_visits', v_new -> 'book_visits'));
  end if;
  return jsonb_build_object('ok', true, 'autonomy', v_new);
end;
$$;
revoke all on function public.assistant_autonomy_set(uuid, text) from public, anon;
grant execute on function public.assistant_autonomy_set(uuid, text) to authenticated;
