-- The Outbox search also finds the lead's own name (migration 20261231998860). Made-up people.
--   A the message's contact and the company, as before   B the lead's own name   C what is never matched   D who may
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();

create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.person(p_label text, p_name text) returns void language sql as $$
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), p_name, '+00 8' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0')) $$;
-- the ids of the messages that the search finds
create function pg_temp.found(p_q text, p_user text default 'a_sales') returns text language plpgsql as $$
declare r text := pg_temp.sc(p_user, format('select public.outbox_list(%L, null, %L)::text', tests.tid('a'), p_q));
begin
  if r like 'ERR:%' then return r; end if;
  return coalesce((select string_agg(case (e ->> 'id')::uuid when tests.rid('m1') then 'm1' when tests.rid('m2') then 'm2' else 'other' end, ',' order by 1) from jsonb_array_elements(r::jsonb) e), '');
end $$;
create function pg_temp.counted(p_q text) returns integer language plpgsql as $$
declare r text := pg_temp.sc('a_sales', format('select public.outbox_summary(%L, %L)::text', tests.tid('a'), p_q));
  n integer := 0; k text;
begin
  if r like 'ERR:%' then return -1; end if;
  foreach k in array array['waiting', 'scheduled', 'sent', 'blocked'] loop   -- the filtered counts (due_now and held_for_later are not filtered)
    n := n + coalesce((r::jsonb ->> k)::integer, 0);
  end loop;
  return n;
end $$;

-- a lead whose message went to Ravi; the lead goes by Lakshmi now (its own contact)
select pg_temp.person('ravi', 'Ravi Kumar');
select pg_temp.person('lakshmi', 'Lakshmi Devi');
insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('l1'), tests.tid('a'), tests.rid('a_company'), tests.rid('ravi'));
select app.outbox_submit_core(tests.uid('a_owner'), tests.rid('m1'), tests.tid('a'), tests.rid('l1'), 'whatsapp', 'Your sarees are ready, Srinivas.', 'en', 'info', 'owner');
update public.leads set contact_id = tests.rid('lakshmi') where id = tests.rid('l1');
select is((select contact_id from public.outbox_messages where id = tests.rid('m1')), tests.rid('ravi'), '(the message keeps the contact it went to)');
-- another lead, nothing to do with these names
select pg_temp.person('gopal', 'Gopal Rao');
insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('l2'), tests.tid('a'), tests.rid('a_company'), tests.rid('gopal'));
select app.outbox_submit_core(tests.uid('a_owner'), tests.rid('m2'), tests.tid('a'), tests.rid('l2'), 'whatsapp', 'Hello Lakshmi, thank you.', 'en', 'info', 'owner');

-- A. as before
select is(pg_temp.found('Ravi'), 'm1', 'A1 the name of the message''s contact finds it');
select is(pg_temp.found('Gopal'), 'm2', 'A2 the other lead by its contact');

-- B. the lead's own name
select is(pg_temp.found('Lakshmi'), 'm1', 'B1 the lead''s own name finds its message too');
select is(pg_temp.found('devi'), 'm1', 'B2 any part of it, in any case');
select is(pg_temp.counted('Lakshmi'), pg_temp.counted('Ravi'), 'B3 the counts per tab find the same message');
select ok(pg_temp.counted('Lakshmi') >= 1, 'B4 (and count it)');

-- C. never the words of a message
select is(pg_temp.found('Srinivas'), '', 'C1 a name in the words of a message is not matched');
select is(pg_temp.found('thank you'), '', 'C2 nor any other words');
select is(pg_temp.found('L_kshmi'), '', 'C3 an underscore is a letter, not a wildcard');
update public.contacts set full_name = 'Erased person' where id = tests.rid('lakshmi');
select is(pg_temp.found('Lakshmi'), '', 'C4 an erased (renamed) contact''s old name finds nothing');
update public.contacts set full_name = 'Lakshmi Devi' where id = tests.rid('lakshmi');

-- D. who may
select is(pg_temp.found('Lakshmi', 'a_viewer'), 'ERR:42501', 'D1 a Viewer reads no message');
select is(pg_temp.sc('b_owner', format('select public.outbox_list(%L, null, %L)::text', tests.tid('a'), 'Lakshmi')), 'ERR:42501', 'D2 nor another business');
select is((select count(*) from pg_proc p where p.oid in ('public.outbox_list(uuid, text, text, date, date, integer, timestamptz, uuid)'::regprocedure, 'public.outbox_summary(uuid, text, date, date)'::regprocedure)
  and p.prosecdef and 'search_path=""' = any (p.proconfig) and not has_function_privilege('anon', p.oid, 'execute')), 2::bigint, 'D3 both stay security-definer with a fixed search_path, and closed to anon');

select * from finish();
rollback;
