-- Sign-up e-mail bounces (migration 20261231995400, 2 Dec 2026): events and the block list hold only keyed hashes; written only by the scheduler account; a repeat changes nothing; a permanent
-- bounce or a complaint blocks the address; the delivery word for a signed-in person; the purge.
begin;
select no_plan();
select tests.seed_two_tenants();
select app.operator_register_scheduler('Outsider@test.local');

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin
  return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;

-- A. who may write
select is(pg_temp.q('a_owner', $q$select public.scheduler_mail_event_record('e1', 'delivered', repeat('a', 64), 'signup_confirm')::text$q$), 'ERR:42501', 'A1 an Owner is not the receiver');
select is(pg_temp.q('a_viewer', $q$select public.scheduler_mail_suppressed(repeat('a', 64))::text$q$), 'ERR:42501', 'A2 nor may a Viewer read the block list');
select is(pg_temp.q('a_owner', $q$insert into signup.mail_events (provider_event_id, kind, email_hash) values ('x', 'delivered', repeat('a', 64))$q$), 'ERR:42501', 'A3 nor straight into the table');
select is(pg_temp.q('a_owner', $q$select count(*)::text from signup.mail_suppressions$q$), 'ERR:42501', 'A4 the block list is not readable');

-- B. what the receiver may store
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('e1', 'delivered', repeat('a', 64), 'signup_confirm') ->> 'recorded'$q$), 'true', 'B1 a delivery');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('e1', 'delivered', repeat('a', 64), 'signup_confirm') ->> 'recorded'$q$), 'false', 'B2 the same event again changes nothing');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('e2', 'opened', repeat('a', 64), null)::text$q$), 'ERR:22023', 'B3 a kind that is not ours is refused');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('e3', 'delivered', 'asha@example.com', null)::text$q$), 'ERR:22023', 'B4 an address is refused: only a 64-character hash');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('e4', 'delivered', repeat('A', 64), null)::text$q$), 'ERR:22023', 'B5 capitals are not a hash');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('e5', 'delivered', repeat('a', 64), 'Sign Up!')::text$q$), 'ERR:23514', 'B6 the purpose is a plain word');
select is((select count(*)::text from signup.mail_suppressions), '0', 'B7 a delivery blocks nothing');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('b1', 'bounced_temporary', repeat('b', 64), 'signup_confirm') ->> 'recorded'$q$), 'true', 'B8 a temporary bounce is stored');
select is((select count(*)::text from signup.mail_suppressions), '0', 'B9 and blocks nothing');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('b2', 'bounced_permanent', repeat('b', 64), 'signup_confirm') ->> 'recorded'$q$), 'true', 'B10 a permanent bounce');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_suppressed(repeat('b', 64))::text$q$), 'true', 'B11 blocks the address');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_suppressed(repeat('a', 64))::text$q$), 'false', 'B12 and only that one');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_suppressed('nonsense')::text$q$), 'false', 'B13 a non-hash is simply not blocked');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('c1', 'complained', repeat('c', 64), 'receipt') ->> 'recorded'$q$), 'true', 'B14 a complaint');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_suppressed(repeat('c', 64))::text$q$), 'true', 'B15 also blocks');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('b2', 'bounced_permanent', repeat('b', 64), 'signup_confirm') ->> 'recorded'$q$), 'false', 'B16 a repeat of the permanent bounce is dropped');
select is((select count(*)::text from signup.mail_suppressions where email_hash = repeat('b', 64)), '1', 'B17 one block');

-- C. the delivery word the sign-up screen reads
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state(repeat('a', 64))$q$), 'delivered', 'C1 delivered');
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state(repeat('b', 64))$q$), 'bounced', 'C2 a permanent bounce of the sign-up mail');
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state(repeat('c', 64))$q$), 'blocked', 'C3 blocked with no recent sign-up bounce (a complaint of another mail)');
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state(repeat('d', 64))$q$), 'unknown', 'C4 nothing heard');
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state('asha@example.com')$q$), 'unknown', 'C5 an address is not a hash: unknown, nothing leaks');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('d1', 'delayed', repeat('d', 64), 'signup_confirm') ->> 'recorded'$q$), 'true', 'C6 a delay');
select is(pg_temp.q('a_viewer', $q$select public.mail_delivery_state(repeat('d', 64))$q$), 'delayed', 'C7 any signed-in person reads the word (the hash is keyed)');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('d2', 'bounced_temporary', repeat('e', 64), 'signup_confirm') ->> 'recorded'$q$), 'true', 'C8 a temporary bounce');
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state(repeat('e', 64))$q$), 'delayed', 'C9 reads as delayed');
select is(pg_temp.q('outsider', $q$select public.mail_delivery_state(repeat('a', 64))$q$), 'delivered', 'C10 the worker may read the word too');
-- the sign-in provider sends the sign-up mail and cannot tag it: an event with no purpose counts, one tagged for another purpose does not
select pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('u1', 'delivered', repeat('f', 64), null) ->> 'recorded'$q$);
select pg_temp.q('outsider', $q$select public.scheduler_mail_event_record('u2', 'delivered', repeat('9', 64), 'receipt') ->> 'recorded'$q$);
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state(repeat('f', 64))$q$), 'delivered', 'C11 an untagged delivery is the sign-up mail');
select is(pg_temp.q('a_owner', $q$select public.mail_delivery_state(repeat('9', 64))$q$), 'unknown', 'C12 a delivery tagged for another purpose is not');

-- D. the purge
update signup.mail_events set created_at = now() - interval '91 days' where provider_event_id in ('e1', 'c1');
update signup.mail_suppressions set created_at = now() - interval '13 months' where email_hash = repeat('c', 64);
select is(pg_temp.q('a_owner', $q$select public.scheduler_purge_mail_events()::text$q$), 'ERR:42501', 'D1 not an Owner');
select is(pg_temp.q('outsider', $q$select public.scheduler_purge_mail_events()::text$q$), '{"mail_events": 2, "mail_suppressions": 1}', 'D2 old events and an old block go');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_suppressed(repeat('c', 64))::text$q$), 'false', 'D3 the old block is gone');
select is(pg_temp.q('outsider', $q$select public.scheduler_mail_suppressed(repeat('b', 64))::text$q$), 'true', 'D4 a recent one stays');

select * from finish();
rollback;
