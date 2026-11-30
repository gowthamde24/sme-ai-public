-- The staff register list (migration 20261231993700, 30 Nov 2026): the split, the credit notes of an invoice and what is left, filters, and totals of the whole period net of credit notes.
begin;
select no_plan();
select tests.seed_two_tenants();
insert into auth.users (id, instance_id, aud, role, email, email_confirmed_at, raw_user_meta_data, created_at, updated_at)
select tests.uid(n), '00000000-0000-0000-0000-000000000000', 'authenticated', 'authenticated', n || '@staff.test', now(), jsonb_build_object('display_name', n), now(), now()
  from unnest(array['s_support', 's_finance']) n;
-- (no 'owner' staff is made here: a database that is in use has one already; owner and finance have the same rights in these actions)
select app.operator_register_staff('s_support@staff.test', 'Anu Support', 'support');
select app.operator_register_staff('s_finance@staff.test', 'Fay Finance', 'finance');

-- like st(), but the token also carries the sign-in steps: a password and a code entered `p_age` seconds ago
create function pg_temp.sc(p_user text, p_age integer, p_sql text) returns text language plpgsql as $$
declare v text;
begin
  perform set_config('request.jwt.claims', json_build_object('sub', tests.uid(p_user), 'role', 'authenticated', 'aal', 'aal2', 'session_id', 'sess-' || p_user || '-0001',
    'amr', json_build_array(json_build_object('method', 'password', 'timestamp', extract(epoch from now())::bigint - 9000), json_build_object('method', 'totp', 'timestamp', extract(epoch from now())::bigint - p_age)))::text, true);
  perform set_config('request.jwt.claim.sub', tests.uid(p_user)::text, true);
  perform set_config('role', 'authenticated', true);
  execute p_sql into v;
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return v;
exception when others then
  reset role;
  perform set_config('request.jwt.claims', '', true); perform set_config('request.jwt.claim.sub', '', true);
  return 'ERR:' || sqlstate;
end $$;



create temp table inv as select pricing.invoice(tests.tid('a'), 'subscription', 'pay_302A', 100000) ->> 'number' as a_number;
select pricing.invoice(tests.tid('a'), 'topup', 'pay_302T', 20000);
select pricing.invoice(tests.tid('b'), 'subscription', 'pay_302B', 5000);
select pricing.invoice(tests.tid('a'), 'credit_note', 'cn_k_30200001', 10000, 1800, (select a_number from inv));
-- (only these four are counted: the search is by the two test workspaces' invoices of today)
create function pg_temp.today() returns text language sql as $$ select (now() at time zone 'Asia/Kolkata')::date::text $$;
create function pg_temp.reg(p_user text, p_kind text, p_q text, p_limit integer default 50) returns text language sql as $$
  select pg_temp.sc(p_user, 10, format($q$select public.admin_money_invoices(%L, %L, %s, null, null, %L, %L)::text$q$, pg_temp.today(), pg_temp.today(), p_limit, p_kind, p_q)) $$;
create temp table r as select pg_temp.reg('s_finance', null, null)::jsonb as j;

select is(pg_temp.reg('a_owner', null, null), 'ERR:SM941', 'A1 a business''s Owner is not Stack19 staff');
select is(pg_temp.reg('s_support', null, null), 'ERR:42501', 'A2 nor is this for support staff');
select is((select i ->> 'credited_paise' || '/' || (i ->> 'creditable_paise') from r, jsonb_array_elements(r.j -> 'items') i where i ->> 'number' = (select a_number from inv)), '11800/106200', 'B1 what was credited and what is left');
select is((select jsonb_array_length(i -> 'credit_notes') from r, jsonb_array_elements(r.j -> 'items') i where i ->> 'number' = (select a_number from inv)), 1, 'B2 the notes are named');
select is((select i ->> 'against_number' || '/' || (i ->> 'creditable_paise') from r, jsonb_array_elements(r.j -> 'items') i where i ->> 'kind' = 'credit_note' and i ->> 'against_number' = (select a_number from inv)),
          (select a_number || '/0' from inv), 'B3 a note names its invoice and cannot itself be credited');
select is((select (r.j #>> '{totals,net,total_paise}')::bigint - ((r.j #>> '{totals,invoices,total_paise}')::bigint - (r.j #>> '{totals,credit_notes,total_paise}')::bigint) from r), 0::bigint, 'C1 net is invoices less credit notes');
select is(pg_temp.reg('s_finance', null, null, 1)::jsonb -> 'totals', (select j -> 'totals' from r), 'C2 the totals are of the whole period, whatever the page holds');
select is(pg_temp.reg('s_finance', 'credit_note', (select a_number from inv))::jsonb #>> '{totals,invoices,count}', '0', 'D1 a filtered list is totalled as filtered');
select is(pg_temp.reg('s_finance', null, (select a_number from inv))::jsonb #>> '{totals,invoices,total_paise}', '118000', 'D2 search by number');
select is(jsonb_array_length(pg_temp.reg('s_finance', null, '%_%')::jsonb -> 'items'), 0, 'D3 what is typed is taken literally');
select is(pg_temp.reg('s_finance', 'refund', null), 'ERR:22023', 'D4 an unknown kind is refused');

select * from finish();
rollback;
