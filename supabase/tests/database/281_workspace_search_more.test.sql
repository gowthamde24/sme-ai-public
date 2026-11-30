-- Search v2 (migration 20261231992794): `limit`, and the groups call, chat, item (what you sell), campaign. Row-level security decides every row; a phone number is only ever "..." and its last four digits.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.open_gate('a');

insert into public.companies (id, tenant_id, name, city) values (tests.rid('co_l'), tests.tid('a'), 'Lakshmi Silks', 'Vijayawada');
insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('k_r'), tests.tid('a'), tests.rid('co_l'), 'Ravi Kumar', '+91 98765 43210');
insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('l_r'), tests.tid('a'), tests.rid('co_l'), tests.rid('k_r'));
insert into public.phone_calls (id, tenant_id, direction, provider, state, contact_id, lead_id) values
  (tests.rid('call1'), tests.tid('a'), 'inbound', 'sandbox', 'queued', tests.rid('k_r'), tests.rid('l_r')),
  (tests.rid('call2'), tests.tid('a'), 'outbound', 'sandbox', 'queued', tests.rid('k_r'), tests.rid('l_r'));
insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (tests.rid('enq1'), tests.tid('a'), tests.rid('l_r'), 'whatsapp', now(), 'hello');
insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, created_by) values (tests.rid('item1'), tests.tid('a'), 'Maroon Kanchi border', 'kanchi_pattu', array['maroon'], '10k_25k', tests.uid('a_owner'));
insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by) values
  (tests.rid('cmp1'), tests.tid('a'), 'Diwali dues reminder', 'payment_due', 'en', 'Dear {{name}}, shop reminds you of {{amount}} due on {{due_date}}', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, tests.uid('a_owner'));

create function pg_temp.s(p_user text, p_q text, p_limit integer default 5, p_tenant text default 'a') returns jsonb language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), format($q$select public.workspace_search(%L, %L, %s)::text$q$, tests.tid(p_tenant), p_q, p_limit))::jsonb;
exception when others then return jsonb_build_object('error', sqlstate);
end $$;
create function pg_temp.titles(d jsonb, k text) returns text language sql as $$
  select coalesce(string_agg(i ->> 'title', ',' order by i ->> 'title'), '') from jsonb_array_elements(d -> 'groups') g, jsonb_array_elements(g -> 'items') i where g ->> 'kind' = k
$$;
create function pg_temp.n(d jsonb, k text) returns integer language sql as $$
  select coalesce(sum(jsonb_array_length(g -> 'items')), 0)::integer from jsonb_array_elements(d -> 'groups') g where g ->> 'kind' = k
$$;

select is(pg_temp.n(pg_temp.s('a_owner', 'ravi'), 'call'), 2, 'A1 the calls of a person are found by name');
select is(pg_temp.n(pg_temp.s('a_owner', 'ravi', 1), 'call'), 1, 'A2 limit 1 gives one call');
select is(pg_temp.n(pg_temp.s('a_owner', '43210'), 'call'), 2, 'A3 the end of a number finds the calls');
select ok(not (pg_temp.s('a_owner', 'ravi')::text like '%98765%'), 'A4 the whole number is never returned');
select is(pg_temp.n(pg_temp.s('a_owner', 'ravi'), 'chat'), 1, 'A5 a customer with a WhatsApp conversation is a chat');
select is(pg_temp.titles(pg_temp.s('a_owner', 'kanchi'), 'item'), 'Maroon Kanchi border', 'A6 what you sell is found by name');
select is(pg_temp.titles(pg_temp.s('a_owner', 'diwali'), 'campaign'), 'Diwali dues reminder', 'A7 a campaign is found by name');
select is(pg_temp.n(pg_temp.s('a_owner', '43210'), 'item'), 0, 'A8 a number never matches an item');
select is(pg_temp.n(pg_temp.s('b_owner', 'ravi', 5, 'a'), 'call'), 0, 'B1 another workspace''s Owner finds nothing');
select is(pg_temp.s('b_owner', 'ravi', 5, 'a') ->> 'error', '42501', 'B2 and is refused outright');
select is(pg_temp.s('a_owner', 'ravi', 0) ->> 'error', '22023', 'C1 limit 0 is refused');
select is(pg_temp.s('a_owner', 'ravi', 11) ->> 'error', '22023', 'C2 limit 11 is refused');
select is(pg_temp.titles(pg_temp.s('a_owner', 'Lakshmi'), 'customer'), 'Lakshmi Silks', 'D1 the old kinds are unchanged');

select * from finish();
rollback;
