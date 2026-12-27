-- Visit replies that come hours late, and offered times that are spread out (migration 20261231998856). Made-up people. The clock is pinned.
--   A the times offered   B a message hours old   C a number is good for a day (migration 20261231998857)   D what comes between, too near, not open   E the visit passed meanwhile (both 20261231998859)
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.open_gate('a');
select app.operator_register_scheduler('outsider@test.local');
update public.platform_flags set enabled = true where key = 'outbox_enabled';

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.w(p_sql text) returns text language sql as $$ select pg_temp.sc('outsider', p_sql) $$;
create function pg_temp.j(p text, k text) returns text language sql as $$ select case when p like 'ERR:%' then p else p::jsonb ->> k end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text) returns void language plpgsql as $$
declare v_phone text := '+0098' || lpad((abs(hashtext(p_label)) % 10000000)::text, 7, '0');
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Ravi Test', v_phone);
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label))::text));
end $$;
create function pg_temp.says(p_id text, p_lead text, p_at timestamptz, p_body text) returns void language sql as $$
  insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body, created_via) values (tests.rid(p_id), tests.tid('a'), tests.rid(p_lead), 'whatsapp', p_at, p_body, 'manual') $$;
create function pg_temp.book(p_visit text, p_lead text, p_slot text, p_date date default '2026-11-04') returns text language sql as $$
  select pg_temp.j(pg_temp.sc('a_owner', format($q$select public.visit_book_choice(%L, %L, %L, %L, %L, 1, null, null, null, 'staff', null, null)::text$q$, tests.rid(p_visit), tests.tid('a'), tests.rid(p_lead), p_date, p_slot)), 'status') $$;
create function pg_temp.sent(p_msg uuid, p_at timestamptz default null) returns void language sql as $$
  update public.outbox_messages set status = 'sent', sent_at = coalesce(p_at, app.outbox_now()), adapter = 'fake', adapter_message_id = p_msg::text where id = p_msg $$;
-- the worker's confirmation, and it went
create function pg_temp.confirm(p_visit text, p_went boolean default true) returns text language plpgsql as $$
declare r text;
begin
  r := pg_temp.j(pg_temp.w(format($q$select public.scheduler_visit_confirmation_send(%L, %L, %L, %L, %L, 'en')::text$q$, tests.tid('a'), tests.rid(p_visit), (select starts_at from public.store_visits where id = tests.rid(p_visit)),
    tests.rid(p_visit || '_m'), 'City Dental' || E'\n' || 'Your visit is confirmed for Wednesday, 4 November at 11:00 am.' || E'\n' || 'To change it reply RESCHEDULE, to cancel reply CANCEL.')), 'result');
  if p_went then perform pg_temp.sent(tests.rid(p_visit || '_m')); end if;
  return r;
end $$;
create function pg_temp.pending() returns jsonb language plpgsql as $$
declare r text;
begin r := pg_temp.w('select public.scheduler_visit_words_pending(50)::text'); return case when r like 'ERR:%' then jsonb_build_array(r) else r::jsonb end; end $$;
create function pg_temp.item(p_id text) returns jsonb language sql as $$ select e from jsonb_array_elements(pg_temp.pending()) e where e ->> 'enquiry_id' = tests.rid(p_id)::text $$;
create function pg_temp.has(p_id text) returns boolean language sql as $$ select pg_temp.item(p_id) is not null $$;
create function pg_temp.answer(p_id text, p_text text default 'These times are free: 1) Thursday, 5 November at 11:00 am', p_user text default 'outsider') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.scheduler_visit_words_submit(%L, %L, 'en', null, false)::text$q$, tests.rid(p_id), p_text)) $$;
-- the same, and it went
create function pg_temp.answered(p_id text, p_text text) returns void language plpgsql as $$
begin perform pg_temp.answer(p_id, p_text); perform pg_temp.sent(md5('auto-reply:' || tests.rid(p_id)::text)::uuid); end $$;
create function pg_temp.st(p text) returns text language sql as $$ select case when p like 'ERR:%' then p else coalesce(p::jsonb #>> '{message,status}', p::jsonb ->> 'outcome') || '/' || coalesce(p::jsonb #>> '{message,reason}', '') end $$;
create function pg_temp.v(p_visit text) returns public.store_visits language sql as $$ select * from public.store_visits where id = tests.rid(p_visit) $$;
create function pg_temp.remind(p_visit text, p_kind text default 'evening_before') returns boolean language sql as $$
  select exists (select 1 from jsonb_array_elements(pg_temp.w(format('select public.scheduler_due_reminders(%L)::text', tests.tid('a')))::jsonb) e where e ->> 'visit_id' = tests.rid(p_visit)::text and e ->> 'kind' = p_kind) $$;

insert into public.outbox_settings (tenant_id, auto_send_enabled, per_customer_daily_limit, quiet_start_hour, quiet_end_hour, updated_by) values (tests.tid('a'), true, 2, 21, 9, tests.uid('a_owner'))
  on conflict (tenant_id) do update set auto_send_enabled = true, per_customer_daily_limit = 2;
insert into integrations.whatsapp_accounts (tenant_id, waba_id, phone_number_id, token_ref, status) values (tests.tid('a'), '1234567890', '9876543210', 'WA_TOKEN_A', 'active');
select pg_temp.sc('a_owner', format($q$select public.visit_settings_set(%L, %L::jsonb, '{}'::date[], 30, 8)$q$, tests.tid('a'),
  (select jsonb_object_agg(d, jsonb_build_object('open', '09:00', 'close', '20:00')) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d)::text));
create or replace function app.appointment_assistant_may(p_tenant uuid) returns boolean language sql stable security definer set search_path = '' as $$ select true $$;   -- (the shop lets the assistant book; 498 J does the same)
create function pg_temp.offer(p_lead text, p_visit text default null) returns jsonb language sql as $$
  select (pg_temp.w(format($q$select public.appointment_offer_slots(%L, %L, 'en', 3, 5, %L)::text$q$, tests.tid('a'), tests.rid(p_lead), case when p_visit is null then null else tests.rid(p_visit) end)))::jsonb -> 'offered' $$;
create function pg_temp.at(p jsonb) returns timestamptz[] language sql as $$ select array_agg((x ->> 'starts_at')::timestamptz order by (x ->> 'starts_at')::timestamptz) from jsonb_array_elements(p) x $$;
-- at most two a day, 2 hours apart, from 2 hours on
create function pg_temp.spread(p jsonb) returns boolean language sql as $$
  select coalesce(bool_and(n <= 2), true) and coalesce((select bool_and(d >= interval '2 hours') from (select t - lag(t) over (partition by x ->> 'date' order by t) d from (select x, (x ->> 'starts_at')::timestamptz t from jsonb_array_elements(p) x) y) z where d is not null), true)
    and coalesce((select bool_and((x ->> 'starts_at')::timestamptz >= app.outbox_now() + interval '2 hours') from jsonb_array_elements(p) x), true)
    from (select x ->> 'date' dd, count(*) n from jsonb_array_elements(p) x group by 1) c $$;

-- A. the times offered
select pg_temp.pin('2026-11-16T10:05:00+05:30');
select pg_temp.mk('a1');
select is(pg_temp.book('va', 'a1', '11:00', '2026-11-17'), 'booked', 'A1 a visit tomorrow at 11:00');
create temp table move_offer as select pg_temp.offer('a1', 'va') as o;
select is(jsonb_array_length((select o from move_offer)), 3, 'A2 three times to move it');
select ok(pg_temp.spread((select o from move_offer)), 'A3 at most two a day, 2 hours apart, none before 12:05 today');
select is((select count(*) from jsonb_array_elements((select o from move_offer)) x where (x ->> 'starts_at')::timestamptz = (pg_temp.v('va')).starts_at), 0::bigint, 'A4 never the time they have already');
select is((pg_temp.at((select o from move_offer)))[1], '2026-11-16T12:30:00+05:30'::timestamptz, 'A5 the first is the first free time from 2 hours on (12:30, not 10:35)');
select is((pg_temp.at((select o from move_offer)))[2], '2026-11-16T14:30:00+05:30'::timestamptz, 'A6 the second is 2 hours after it');
select is(((pg_temp.at((select o from move_offer)))[3] at time zone 'Asia/Kolkata')::date, '2026-11-17'::date, 'A7 the third is on the next open day');
create temp table new_offer as select pg_temp.offer('a1') as o;
select ok(pg_temp.spread((select o from new_offer)) and jsonb_array_length((select o from new_offer)) = 3, 'A8 the same rule for a new visit in the chat');
select pg_temp.pin('2026-11-16T18:30:00+05:30');
create temp table evening_offer as select pg_temp.offer('a1', 'va') as o;
select ok((select bool_and(((x ->> 'starts_at')::timestamptz at time zone 'Asia/Kolkata')::date > '2026-11-16'::date) from jsonb_array_elements((select o from evening_offer)) x), 'A9 late in the day: nothing today (the shop closes at 20:00)');
select ok(pg_temp.spread((select o from evening_offer)), 'A10 and the next days are spread out too');
select is((select count(*) from jsonb_array_elements((select o from evening_offer)) x where (x ->> 'starts_at')::timestamptz = (pg_temp.v('va')).starts_at), 0::bigint, 'A11 and not their own time tomorrow');
select is(has_function_privilege('authenticated', 'app.visit_offer_times(uuid, integer, integer, timestamptz)', 'execute') or has_function_privilege('service_role', 'app.visit_offer_times(uuid, integer, integer, timestamptz)', 'execute'), false, 'A12 the helper is nobody''s door');

-- B. a message hours old
select pg_temp.pin('2026-11-03T17:49:00+05:30');
select pg_temp.mk('b1');
select pg_temp.says('b1_hi', 'b1', '2026-11-03T16:00:00+05:30', 'Hello');   -- (they wrote first: the confirmation may go)
select is(pg_temp.book('vb', 'b1', '11:00'), 'booked', 'B1 a visit tomorrow');
select is(pg_temp.confirm('vb'), 'sent', 'B2 the confirmation names RESCHEDULE and CANCEL');
select pg_temp.says('b1_r', 'b1', '2026-11-03T18:07:00+05:30', 'cancel');
select pg_temp.pin('2026-11-03T18:08:00+05:30');
select is((pg_temp.item('b1_r') ->> 'late')::boolean, false, 'B3 a minute old: not late');
select pg_temp.pin('2026-11-03T20:06:00+05:30');
select is((pg_temp.item('b1_r') ->> 'late')::boolean, false, 'B4 just under 2 hours: not late yet');
select pg_temp.pin('2026-11-03T20:30:00+05:30');
select is((pg_temp.item('b1_r') ->> 'late')::boolean, true, 'B5 the worker was down: hours old, it says so');
select is(pg_temp.w(format($q$select public.scheduler_visit_wish(%L, 'cancel_visit')::text$q$, tests.rid('b1_r')))::jsonb ->> 'status', 'late', 'B6 a clear cancel hours later is not carried out');
select is((pg_temp.v('vb')).status, 'confirmed', 'B7 the visit stays');
select is(pg_temp.st(pg_temp.answer('b1_r', 'Your visit is cancelled.')), 'late/', 'B8 no answer is made for it');
select is((select count(*) from public.outbox_messages where id = md5('auto-reply:' || tests.rid('b1_r')::text)::uuid), 0::bigint, 'B9 (nothing in the outbox)');
select is((select result from workspace.visit_words where enquiry_id = tests.rid('b1_r')), 'other', 'B10 it is written down as looked at');
select is((select result || '/' || note from workspace.auto_reply_done where enquiry_id = tests.rid('b1_r')), 'skipped/too late for an automatic answer', 'B11 and the usual reply leaves it alone');
select is(pg_temp.has('b1_r'), false, 'B12 it is not handed over again');
-- a message within 2 hours is answered as before
select pg_temp.mk('b2');
select pg_temp.pin('2026-11-03T17:49:00+05:30');
select pg_temp.says('b2_hi', 'b2', '2026-11-03T16:00:00+05:30', 'Hello');
select is(pg_temp.book('vb2', 'b2', '12:00'), 'booked', 'B13 another visit');
select is(pg_temp.confirm('vb2'), 'sent', 'B14 confirmed');
select pg_temp.says('b2_r', 'b2', '2026-11-03T20:10:00+05:30', 'Reschedule');
select pg_temp.pin('2026-11-03T20:30:00+05:30');
select is((pg_temp.item('b2_r') ->> 'late')::boolean, false, 'B15 twenty minutes old: not late');
select is(pg_temp.st(pg_temp.answer('b2_r')), 'queued/auto_allowed', 'B16 and answered');

-- C. a number is good for a day (20261231998857)
create function pg_temp.choose(p_lead text, p_n integer, p_id text) returns text language sql as $$
  select pg_temp.w(format('select public.appointment_book_choice(%L, %L, %s, %L)::text', tests.tid('a'), tests.rid(p_lead), p_n, tests.rid(p_id))) $$;
select pg_temp.pin('2026-11-20T10:00:00+05:30');
select pg_temp.mk('c1');
select is(pg_temp.book('vc', 'c1', '16:00', '2026-11-21'), 'booked', 'C1 a visit tomorrow at 16:00');
create temp table c_offer as select pg_temp.offer('c1', 'vc') as o;
select is((select expires_at from public.booking_offers where lead_id = tests.rid('c1') and state = 'open'), '2026-11-21T10:00:00+05:30'::timestamptz, 'C2 the offer is good for 24 hours');
select is((pg_temp.at((select o from c_offer)))[1], '2026-11-20T12:00:00+05:30'::timestamptz, 'C3 (its first time is today at 12:00)');
select pg_temp.pin('2026-11-20T15:00:00+05:30');
select is(pg_temp.j(pg_temp.choose('c1', 1, 'c1_pick1'), 'status'), 'too_near', 'C4 five hours later "1" names a time that is past: not "taken", and fresh times are offered');
select is((pg_temp.v('vc')).starts_at, '2026-11-21T16:00:00+05:30'::timestamptz, 'C5 the visit stays');
select is(pg_temp.j(pg_temp.choose('c1', 3, 'c1_pick3'), 'moved'), 'true', 'C6 "3" names a time tomorrow that is still free: moved');
select is((pg_temp.v('vc')).starts_at, ((select o from c_offer) #>> '{2,starts_at}')::timestamptz, 'C7 to exactly that time');
-- something written by the business after the offer: the number may be about that
select pg_temp.mk('c2');
select is(pg_temp.book('vc2', 'c2', '17:00', '2026-11-21'), 'booked', 'C8 another visit');
select pg_temp.offer('c2', 'vc2');
-- (the shop wrote from its WhatsApp phone app ten minutes after the offer)
insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, sent_at, body)
  select tests.tid('a'), tests.rid('c2'), tests.rid('c2_c'), pg_temp.h('c2'), 'wamid.t506', 'text', b.created_at + interval '10 minutes', 'We have 1) silk 2) cotton.'
    from public.booking_offers b where b.lead_id = tests.rid('c2') and b.state = 'open';
select pg_temp.pin('2026-11-20T15:20:00+05:30');
select is(pg_temp.j(pg_temp.choose('c2', 2, 'c2_pick2'), 'status'), 'no_offer', 'C9 the shop wrote something since the offer: the number does not book');
select is((pg_temp.v('vc2')).starts_at, '2026-11-21T17:00:00+05:30'::timestamptz, 'C10 the visit stays');
select ok(pg_get_functiondef('public.scheduler_visit_wish(uuid, text, integer)'::regprocedure) like '%l.at <= v_now - interval ''24 hours''%'
      and pg_get_functiondef('public.scheduler_visit_words_pending(integer)'::regprocedure) like '%a.at > v_now - interval ''24 hours''%', 'C11 "which visit" is good for a day too');

-- D. what comes between the offer and the number (20261231998859)
create function pg_temp.msg(p_id uuid, p_lead text, p_made timestamptz, p_sent timestamptz, p_status text default 'queued') returns void language plpgsql as $$
begin
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, company_id, channel, body, language, category, source, status, reason, request_sha256, created_by, created_at)
  values (p_id, tests.tid('a'), tests.rid(p_lead), tests.rid(p_lead || '_c'), tests.rid('a_company'), 'whatsapp', 'We have 1) silk 2) cotton 3) linen.', 'en', 'other', 'assistant', p_status, case p_status when 'needs_approval' then 'uncertain' else 'auto_allowed' end,
          pg_temp.h(p_id::text), tests.uid('a_owner'), p_made);
  if p_sent is not null then perform pg_temp.sent(p_id, p_sent); end if;
end $$;
-- customer dN with a visit on Friday 27 November; "Reschedule" at 09:59:30 on Monday 23, the offer at 10:00
create function pg_temp.moving(p_n text) returns void language plpgsql as $$
begin
  perform pg_temp.pin('2026-11-23T10:00:00+05:30');
  perform pg_temp.mk('d' || p_n);
  if pg_temp.book('vd' || p_n, 'd' || p_n, '11:00', '2026-11-27') <> 'booked' then raise exception 'no visit d%', p_n; end if;
  perform pg_temp.says('d' || p_n || '_r', 'd' || p_n, '2026-11-23T09:59:30+05:30', 'Reschedule');
  if (pg_temp.at(pg_temp.offer('d' || p_n, 'vd' || p_n)))[1] is distinct from '2026-11-23T12:00:00+05:30'::timestamptz then raise exception 'no offer d%', p_n; end if;
end $$;
-- the number as the worker sends it: the id is made from the customer's message
create function pg_temp.number(p_n text, p_choice integer, p_wrote timestamptz) returns text language plpgsql as $$
begin
  perform pg_temp.says('d' || p_n || '_n' || p_choice || p_wrote::text, 'd' || p_n, p_wrote, p_choice::text);
  return pg_temp.j(pg_temp.w(format('select public.appointment_book_choice(%L, %L, %s, %L)::text', tests.tid('a'), tests.rid('d' || p_n), p_choice,
    extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment:' || tests.tid('a') || ':' || tests.rid('d' || p_n) || ':' || tests.rid('d' || p_n || '_n' || p_choice || p_wrote::text)))), 'status');
end $$;
select pg_temp.moving('1');
select pg_temp.pin('2026-11-23T10:15:00+05:30');
select is(pg_temp.number('1', 1, '2026-11-23T10:14:00+05:30') || (pg_temp.v('vd1')).starts_at::text, 'booked' || '2026-11-23T12:00:00+05:30'::timestamptz::text, 'D1 the first time that was offered can be chosen some minutes later');
select pg_temp.moving('2');
select pg_temp.pin('2026-11-23T11:31:00+05:30');
select is(pg_temp.number('2', 1, '2026-11-23T11:30:30+05:30'), 'too_near', 'D2 less than 30 minutes before it: too near');
select pg_temp.moving('3');
select pg_temp.msg(md5('auto-reply:' || tests.rid('d3_r')::text)::uuid, 'd3', '2026-11-23T10:00:01+05:30', '2026-11-23T10:05:00+05:30');
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('3', 2, '2026-11-23T10:19:00+05:30'), 'booked', 'D3 the offer''s own message, also when it went five minutes later (an OK was needed)');
select pg_temp.moving('4');
select pg_temp.msg(tests.rid('d4_draft'), 'd4', '2026-11-23T10:05:00+05:30', null, 'needs_approval'); select pg_temp.msg(tests.rid('d4_wait'), 'd4', '2026-11-23T10:06:00+05:30', null);
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('4', 2, '2026-11-23T10:19:00+05:30'), 'booked', 'D4 a draft that waits for an OK and a message in the queue reached nobody');
select pg_temp.moving('5');
select pg_temp.msg(tests.rid('d5_other'), 'd5', '2026-11-23T10:05:00+05:30', '2026-11-23T10:05:02+05:30');
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('5', 2, '2026-11-23T10:19:00+05:30'), 'no_offer', 'D5 a message of the business that went after the offer: the number may be about that');
select is((pg_temp.v('vd5')).starts_at, '2026-11-27T11:00:00+05:30'::timestamptz, 'D6 the visit stays');
select pg_temp.moving('6');
select pg_temp.msg(tests.rid('d6_other'), 'd6', '2026-11-23T08:00:00+05:30', '2026-11-23T10:01:00+05:30');
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('6', 2, '2026-11-23T10:19:00+05:30'), 'no_offer', 'D7 made before the offer and sent after it (also a minute after): what counts is when it reached them');
select pg_temp.moving('7');
select pg_temp.msg(tests.rid('d7_other'), 'd7', '2026-11-23T10:19:30+05:30', '2026-11-23T10:19:31+05:30');
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('7', 2, '2026-11-23T10:19:00+05:30'), 'booked', 'D8 what went after the number changes nothing about what they meant');
select pg_temp.moving('8');
select is(pg_temp.number('8', 2, '2026-11-23T09:59:40+05:30'), 'no_offer', 'D9 a number from before the offer does not answer it');
select pg_temp.moving('9');
select pg_temp.sc('a_owner', format($q$select public.visit_settings_set(%L, %L::jsonb, array['2026-11-23']::date[], 30, 8)$q$, tests.tid('a'),
  (select jsonb_object_agg(d, jsonb_build_object('open', '09:00', 'close', '20:00')) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d)::text));
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('9', 2, '2026-11-23T10:19:00+05:30'), 'not_open', 'D10 the shop closed that day since the offer: said so, not "taken" and no error');
select pg_temp.sc('a_owner', format($q$select public.visit_settings_set(%L, %L::jsonb, '{}'::date[], 30, 1)$q$, tests.tid('a'),
  (select jsonb_object_agg(d, jsonb_build_object('open', '09:00', 'close', '20:00')) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d)::text));
select pg_temp.pin('2026-11-23T10:00:00+05:30');
select pg_temp.mk('d10'), pg_temp.mk('d11');
select is(pg_temp.book('vd10', 'd10', '19:00', '2026-11-28'), 'booked', 'D11 (one place at a time now)');
create temp table last_offer as select pg_temp.offer('d10', 'vd10') as o;
select pg_temp.book('vd11', 'd11', (select o #>> '{0,start}' from last_offer), (select (o #>> '{0,date}')::date from last_offer));
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('10', 1, '2026-11-23T10:19:00+05:30'), 'taken', 'D12 "taken" when somebody else has it');
select is(has_function_privilege('authenticated', 'app.visit_offer_stands(public.booking_offers, timestamptz)', 'execute') or has_function_privilege('service_role', 'app.visit_offer_stands(public.booking_offers, timestamptz)', 'execute'), false, 'D13 the rule is nobody''s door');

-- the same number, saved as two contacts
select pg_temp.pin('2026-11-23T10:00:00+05:30');
select pg_temp.sc('a_owner', format($q$select public.visit_settings_set(%L, %L::jsonb, '{}'::date[], 30, 8)$q$, tests.tid('a'),
  (select jsonb_object_agg(d, jsonb_build_object('open', '09:00', 'close', '20:00')) from unnest(array['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']) d)::text));
select pg_temp.moving('12'), pg_temp.moving('13'); select pg_temp.mk('d12b'), pg_temp.mk('d13b');
select tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid('d12b_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h('d12'))::text));
select is((select count(*)::integer from suppression.contact_keys where tenant_id = tests.tid('a') and phone_hmac = pg_temp.h('d12')), 2, 'D14 (one phone, two contacts)');
select pg_temp.msg(tests.rid('d12_other'), 'd12b', '2026-11-23T10:05:00+05:30', '2026-11-23T10:05:02+05:30'), pg_temp.msg(tests.rid('d13_other'), 'd13b', '2026-11-23T10:05:00+05:30', '2026-11-23T10:05:02+05:30');
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('12', 2, '2026-11-23T10:19:00+05:30') || (pg_temp.v('vd12')).starts_at::text, 'no_offer' || '2026-11-27T11:00:00+05:30'::timestamptz::text, 'D15 the shop''s numbered question went under the second contact: "2" moves nothing');
select is(pg_temp.number('13', 2, '2026-11-23T10:19:00+05:30'), 'booked', 'D16 a message to somebody else changes nothing');
-- an offer for a NEW visit, and the shop books one meanwhile
create function pg_temp.fresh(p_n text) returns timestamptz language plpgsql as $$
begin
  perform pg_temp.pin('2026-11-23T10:00:00+05:30'); perform pg_temp.mk('d' || p_n); perform pg_temp.says('d' || p_n || '_r', 'd' || p_n, '2026-11-23T09:59:30+05:30', 'I want to visit');
  return (pg_temp.at(pg_temp.offer('d' || p_n)))[1];
end $$;
select is(pg_temp.fresh('14'), '2026-11-23T12:00:00+05:30'::timestamptz, 'D17 times for a new visit');
select is(pg_temp.book('vd14', 'd14', '12:00', '2026-11-23'), 'booked', 'D18 the shop books the first of them itself');
select pg_temp.pin('2026-11-23T10:20:00+05:30');
select is(pg_temp.number('14', 1, '2026-11-23T10:18:00+05:30') || '/' || pg_temp.number('14', 2, '2026-11-23T10:19:00+05:30'), 'have_visit/have_visit', 'D19 the same time is no error, and another time is no second visit');
select is((select count(*)::integer from public.store_visits where lead_id = tests.rid('d14')), 1, 'D20 one visit');
-- a number that is read hours late, automatic replies off
select pg_temp.moving('15'); select pg_temp.confirm('vd15');
select pg_temp.says('d15_two', 'd15', '2026-11-23T10:10:00+05:30', '2');
select pg_temp.pin('2026-11-23T13:00:00+05:30');
select is((pg_temp.item('d15_two') ->> 'late') || '/' || (pg_temp.item('d15_two') ->> 'move_offer'), 'true/true', 'D21 a number three hours old is handed over as late, with its offer');
select is(pg_temp.st(pg_temp.answer('d15_two', 'Done.')), 'late/', 'D22 nothing was moved: no answer goes');
delete from workspace.visit_words where enquiry_id = tests.rid('d15_two'); delete from workspace.auto_reply_done where enquiry_id = tests.rid('d15_two');
select is(pg_temp.j(pg_temp.w(format('select public.appointment_book_choice(%L, %L, 2, %L)::text', tests.tid('a'), tests.rid('d15'),
    extensions.uuid_generate_v5(extensions.uuid_ns_url(), 'sme-ai-appointment:' || tests.tid('a') || ':' || tests.rid('d15') || ':' || tests.rid('d15_two')))), 'moved'), 'true', 'D23 the offer stands and the time is free: moved');
select is(pg_temp.st(pg_temp.answer('d15_two', 'Done.')), 'queued/auto_allowed', 'D24 and they hear it');
-- the shop cancels the visit that was to be moved, then the number comes, automatic replies off
create function pg_temp.gone(p_n text) returns void language plpgsql as $$
begin update public.store_visits set status = 'cancelled', closed_at = app.outbox_now() where id = tests.rid('vd' || p_n); end $$;
select pg_temp.moving('16'); select pg_temp.confirm('vd16'); select pg_temp.gone('16');
select pg_temp.moving('17'); select pg_temp.gone('17');
select pg_temp.moving('18'); select pg_temp.gone('18');
select pg_temp.says('d16_two', 'd16', '2026-11-23T10:10:00+05:30', '2'), pg_temp.says('d17_two', 'd17', '2026-11-23T10:10:00+05:30', '2.'), pg_temp.says('d18_q', 'd18', '2026-11-23T10:10:00+05:30', '2 kg rice please');
select pg_temp.pin('2026-11-23T10:12:00+05:30');
select is((pg_temp.item('d16_two') ->> 'move_offer') || '/' || (pg_temp.item('d16_two') ->> 'late') || '/' || ((pg_temp.item('d16_two') ->> 'visit_at')::timestamptz = '2026-11-27T11:00:00+05:30'::timestamptz)::text, 'true/false/true', 'D25 the number is handed over, with that visit');
select is((select (r ->> 'status') || '/' || ((r ->> 'starts_at')::timestamptz = '2026-11-27T11:00:00+05:30'::timestamptz)::text from (select pg_temp.w(format('select public.appointment_book_choice(%L, %L, 2, %L)::text', tests.tid('a'), tests.rid('d16'), tests.rid('d16_pick')))::jsonb r from generate_series(1, 2)) q limit 1), 'no_visit/true', 'D26 which visit it was, for the team');
select is(pg_temp.st(pg_temp.answer('d16_two', 'Our team was told.')) || pg_temp.has('d16_two')::text, 'queued/auto_allowedfalse', 'D27 answered, once');
select is(pg_temp.has('d17_two')::text || pg_temp.st(pg_temp.answer('d17_two', 'Our team was told.')) || pg_temp.has('d17_two')::text, 'truequeued/auto_allowedfalse', 'D28 also when only the offer told them of the visit: never handed over again and again');
select is(pg_temp.has('d18_q'), false, 'D29 any other message stays with the usual reply');

-- E. the visit's time passed while the message was waiting
select pg_temp.pin('2026-12-01T10:00:00+05:30');
select pg_temp.mk(x), pg_temp.says(x || '_hi', x, '2026-12-01T09:50:00+05:30', 'Hello') from unnest(array['e1', 'e2', 'e3']) x;
select is(pg_temp.book('ve1', 'e1', '12:00', '2026-12-01') || pg_temp.book('ve2', 'e2', '18:30', '2026-12-01') || pg_temp.book('ve3', 'e3', '12:30', '2026-12-01'), 'bookedbookedbooked', 'E1 (visits today)');
select pg_temp.confirm('ve1'); select pg_temp.confirm('ve2'); select pg_temp.confirm('ve3');
select pg_temp.says('e1_x', 'e1', '2026-12-01T11:00:00+05:30', 'Cancel'), pg_temp.says('e2_x', 'e2', '2026-12-01T11:00:00+05:30', 'Reschedule');
select pg_temp.pin('2026-12-01T15:00:00+05:30');
select is((pg_temp.item('e1_x') ->> 'late') || '/' || ((pg_temp.item('e1_x') ->> 'visit_at')::timestamptz = '2026-12-01T12:00:00+05:30'::timestamptz)::text, 'true/true', 'E2 a CANCEL whose visit time passed during the outage is handed over, with that visit');
select is((select (r ->> 'status') || '/' || (r ->> 'wish') || '/' || ((r ->> 'visit_id')::uuid = tests.rid('ve1'))::text from (select pg_temp.w(format('select public.scheduler_visit_wish(%L, %L)::text', tests.rid('e1_x'), 'cancel'))::jsonb r) q), 'late/cancel/true', 'E3 late, which visit and which wish');
select is((pg_temp.v('ve1')).status, 'confirmed', 'E4 nothing is changed');
select is((select (r ->> 'status') || '/' || (r ->> 'wish') || '/' || ((r ->> 'visit_id')::uuid = tests.rid('ve2'))::text from (select pg_temp.w(format('select public.scheduler_visit_wish(%L, %L)::text', tests.rid('e2_x'), 'move'))::jsonb r) q), 'late/move/true', 'E5 a RESCHEDULE for later today too');
select pg_temp.w(format('select public.scheduler_visit_words_seen(%L)::text', tests.rid('e1_x')));
select is(pg_temp.has('e1_x'), false, 'E6 once');
select pg_temp.says('e3_x', 'e3', '2026-12-01T14:59:00+05:30', 'Cancel');
select is(pg_temp.has('e3_x'), false, 'E7 a message written after the visit is not about it');
select is((select r ->> 'status' from (select pg_temp.w(format('select public.scheduler_visit_wish(%L, %L)::text', tests.rid('e3_x'), 'cancel'))::jsonb r) q), 'no_visit', 'E8 nor late');
select pg_temp.mk('e4'); select pg_temp.says('e4_x', 'e4', '2026-12-01T11:00:00+05:30', 'cancel my order');
select is((select (r ->> 'status') || coalesce(r ->> 'visit_id', '-') from (select pg_temp.w(format('select public.scheduler_visit_wish(%L, %L)::text', tests.rid('e4_x'), 'tell'))::jsonb r) q), 'late-', 'E9 late and no visit: there is nothing to tell the team');

select * from finish();
rollback;
