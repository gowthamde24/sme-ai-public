-- The functions the phone server asks a second time when a connection died (CALL_READS in services/ai-api/app/telephony/inbound_store.py) must only read. Asked of the real catalogue, so every later patch
-- made with pg_get_functiondef counts too. STABLE: the API runs them in a read-only transaction, so a write is refused by the database itself (see 402). tests/test_warm_connections.py keeps the list equal to the code's.
begin;
select no_plan();

create temp table call_reads (name text) on commit drop;
insert into call_reads values
  ('call_corrections_for_call'),
  ('call_sound_for_call'),
  ('commerce_order_facts'),
  ('employee_runtime'),
  ('phone_fact_pack'),
  ('phone_monitored_for_call'),
  ('phone_qualification_for_call'),
  ('talk_training_for_call'),
  ('visit_slots_for_call');

select is((select count(distinct p.proname)::integer from pg_proc p join pg_namespace n on n.oid = p.pronamespace join call_reads c on c.name = p.proname where n.nspname = 'public'),
          (select count(*)::integer from call_reads), 'A1 every repeated function exists');
select is((select coalesce(string_agg(p.oid::regprocedure::text, ', ' order by p.proname), '') from pg_proc p join pg_namespace n on n.oid = p.pronamespace join call_reads c on c.name = p.proname
            where n.nspname = 'public' and p.provolatile not in ('s', 'i')), '', 'A2 every form of every repeated function only reads (STABLE)');

select * from finish();
rollback;
