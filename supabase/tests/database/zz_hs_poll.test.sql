begin;
select no_plan();
select is((select coalesce(string_agg(c.type || ' tested=' || coalesce(c.last_test_ok::text, '-') || ' reason=' || coalesce(c.last_test_reason, '-') || ' test_at=' || coalesce(c.last_test_at::text, '-') || ' sv=' || c.secret_version::text, E'\n'), 'none') from public.crm_connections c where c.tenant_id = '63e9ce7f-1343-45c3-b3d4-2c1f59253aae' and c.type = 'hubspot')
  || E'\nDELIV: ' || (select coalesce(string_agg(d.event || ' ' || d.status || ' att=' || d.attempts || ' code=' || coalesce(d.last_status_code::text, '-') || ' err=' || coalesce(d.last_error, '-') || ' result=' || coalesce(d.result, '-') || ' at=' || d.created_at::text, E'\n' order by d.created_at desc), 'none') from public.crm_deliveries d join public.crm_connections c on c.id = d.connection_id where d.tenant_id = '63e9ce7f-1343-45c3-b3d4-2c1f59253aae' and c.type = 'hubspot' and d.created_at > '2026-12-05 16:51:00+00'), 'x', 'HSP');
select * from finish();
rollback;
