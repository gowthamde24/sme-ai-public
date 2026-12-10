-- TODAY HEADS-UP: TWO-STEP SIGN-IN IS OFF (10 Dec 2026, the 9 Dec app audit). Today's "Needs you" shows `two_step_off` to an OWNER who has not turned on an authenticator
-- ("Protect your account: turn on two-step sign-in", one button to Settings > Security). The second factor stays optional for everyone (ADR 0115): this is a nudge, never a block.
--   * app.today_two_step_off(tenant): one row for the signed-in caller when the caller is an Owner of the tenant and has no verified authenticator (app.second_factor_on); the row's id is stable per person and workspace
--     (it is a state, not an event: it disappears the moment the factor is verified). It tells a person nothing but their own setting.
--   * public.today_summary gets the item by the same guarded patch as `credits_low` (992210): it stops with an error, changing nothing, when the function is not the text this migration expects.
-- The API shows the kind only with TODAY_TWO_STEP_HEADS_UP on (off by default); the database always answers.
create function app.today_two_step_off(p_tenant uuid) returns table (id uuid, at timestamptz)
language sql
stable
security definer
set search_path = ''
as $$
  select md5('two_step_off:' || p_tenant::text || ':' || auth.uid()::text)::uuid, app.outbox_now()
   where auth.uid() is not null and app.has_tenant_role(p_tenant, array['owner']::public.app_role[])
     and not app.second_factor_on(auth.uid())
$$;
revoke all on function app.today_two_step_off(uuid) from public;
grant execute on function app.today_two_step_off(uuid) to authenticated;   -- today_summary runs as the caller; this answers the caller's own row and only for an Owner of that workspace

do $patch$
declare
  v_def    text := pg_get_functiondef('public.today_summary(uuid)'::regprocedure);
  v_marker constant text := E'      from app.today_phone_needs_prices(p_tenant_id) pp\n     where v_decider\n';
  v_new    text;
begin
  if position(v_marker in v_def) = 0 or position('two_step_off' in v_def) > 0 then
    raise exception 'needs-you: the Today function is not the one this migration expects';
  end if;
  v_new := replace(v_def, v_marker, v_marker
    || E'    union all\n'
    || E'    select ''two_step_off'', ts.id, ''Your account''::text, null::text, ''followup_desk'', ''two_step'', null::bigint, ts.at, ''security'', p_tenant_id\n'
    || E'      from app.today_two_step_off(p_tenant_id) ts\n'
    || E'     where v_decider\n');
  execute v_new;
end
$patch$;
