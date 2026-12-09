-- A workspace holds at most 5,000 TEST leads (developer test keys; they are removed after 30 days). One row can be about 16 KB, so this bounds what test data a workspace keeps in the database.
-- A trigger, so every way of adding one (POST /leads, POST /campaigns) obeys it. DL006 -> 409 sandbox_full. Reverse: drop the trigger and the two functions.
create function app.developer_sandbox_lead_limit() returns integer
language sql immutable
set search_path = ''
as $$ select 5000 $$;
revoke all on function app.developer_sandbox_lead_limit() from public, anon, authenticated, service_role;

create function app.developer_sandbox_leads_bounded() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_limit integer := app.developer_sandbox_lead_limit();
begin
  if (select count(*) from (select 1 from public.developer_sandbox_leads l where l.tenant_id = new.tenant_id limit v_limit) held) >= v_limit then
    raise exception 'this workspace holds the most test leads it may' using errcode = 'DL006';
  end if;
  return new;
end;
$$;
revoke all on function app.developer_sandbox_leads_bounded() from public, anon, authenticated, service_role;

create trigger developer_sandbox_leads_bounded before insert on public.developer_sandbox_leads for each row execute function app.developer_sandbox_leads_bounded();
