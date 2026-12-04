-- Migration 20261231996500: search the words said on calls.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin return tests.scalar_as(case when p_user = 'anon' then null else tests.uid(p_user) end, p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.s(p_user text, p_t text, p_args text) returns jsonb language plpgsql as $$
declare v text;
begin v := tests.scalar_as(tests.uid(p_user), format('select public.phone_calls_search(%L, %s)::text', tests.tid(p_t), p_args)); return v::jsonb; end $$;

insert into public.phone_calls (id, tenant_id, direction, provider, state, created_at, ended_at, contact_id, transcript, language) values
  (tests.rid('a_c1'), tests.tid('a'), 'inbound', 'sandbox', 'completed', now() - interval '3 days', now() - interval '3 days', tests.rid('a_contact'),
     '[{"who": "caller", "text": "మీ దగ్గర చీరలు ఉన్నాయా", "text_en": "do you have sarees", "t": 1.5}, {"who": "assistant", "text": "అవును అండీ, silk sarees ఉన్నాయి", "text_en": "yes, silk sarees are there", "t": 4.0}, {"who": "caller", "text": "ధర ఎంత", "t": 9}]'::jsonb, 'te'),
  (tests.rid('a_c2'), tests.tid('a'), 'outbound', 'sandbox', 'completed', now() - interval '2 days', now() - interval '2 days', null,
     '[{"who": "assistant", "text": "We have silk sarees in stock", "t": 1}, {"who": "caller", "text": "okay thanks", "t": 3}]'::jsonb, 'en'),
  (tests.rid('a_c3'), tests.tid('a'), 'inbound', 'sandbox', 'completed', now() - interval '1 days', now() - interval '1 days', null,
     '[{"who": "caller", "text": "I want cotton kurtas", "t": 2}]'::jsonb, 'en'),
  (tests.rid('a_c4'), tests.tid('a'), 'inbound', 'sandbox', 'completed', now() - interval '1 hours', now() - interval '1 hours', null, null, 'en'),
  (tests.rid('b_c1'), tests.tid('b'), 'inbound', 'sandbox', 'completed', now() - interval '1 days', now() - interval '1 days', null,
     '[{"who": "caller", "text": "silk sarees of the other workspace", "t": 2}]'::jsonb, 'en');

select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'silk'$$) -> 'items'), 2, 'S1 a word finds the calls that contain it (both sides count by default)');
select is((pg_temp.s('a_owner', 'a', $$'silk'$$) -> 'items' -> 0 ->> 'call_id'), tests.rid('a_c2')::text, 'S2 newest call first');
select is(jsonb_array_length(pg_temp.s('a_admin', 'a', $$'silk'$$) -> 'items'), 2, 'S3 an Admin may search');
select is(pg_temp.q('a_sales', format($q$select public.phone_calls_search(%L, 'silk')::text$q$, tests.tid('a'))), 'ERR:42501', 'S4 Sales may not');
select is(pg_temp.q('b_owner', format($q$select public.phone_calls_search(%L, 'silk')::text$q$, tests.tid('a'))), 'ERR:42501', 'S5 nor another workspace''s Owner');
select is(jsonb_array_length(pg_temp.s('b_owner', 'b', $$'silk'$$) -> 'items'), 1, 'S6 a workspace sees only its own calls (b finds one)');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'silk sarees'$$) -> 'items'), 2, 'S7 several words: all must be in the call');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'silk kurtas'$$) -> 'items'), 0, 'S8 ... words from two different calls do not match');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'sar'$$) -> 'items'), 2, 'S9 a word START matches (sar finds sarees)');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'చీర'$$) -> 'items'), 1, 'S10 Telugu: the start of a word finds the whole word (చీర finds చీరలు)');
select is(pg_temp.s('a_owner', 'a', $$'చీర'$$) -> 'items' -> 0 -> 'matches' -> 0 ->> 'i', '0', 'S11 the matching line is given with its position');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'sarees', 'caller'$$) -> 'items'), 1, 'S12 who = caller: only what the caller said counts (the English line of the first call)');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'silk', 'caller'$$) -> 'items'), 0, 'S13 ... silk was said only by the assistant');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'sarees', 'any', 'outbound'$$) -> 'items'), 1, 'S14 direction filter');
select is(pg_temp.s('a_owner', 'a', $$'sarees', 'any', 'any', 1, 0$$) ->> 'has_more', 'true', 'S15 has_more when another page exists');
select is(pg_temp.s('a_owner', 'a', $$'sarees', 'any', 'any', 1, 0$$) ->> 'next_offset', '1', 'S16 ... and where it starts');
select is(pg_temp.s('a_owner', 'a', $$'sarees', 'any', 'any', 1, 1$$) ->> 'has_more', 'false', 'S17 the last page has no more');
select is(pg_temp.s('a_owner', 'a', $$'zzzz'$$) ->> 'limited', 'false', 'S18 an empty result is plain');
select is(jsonb_array_length(pg_temp.s('a_owner', 'a', $$'%silk%'$$) -> 'items'), 2, 'S19 wildcard characters are only separators');
select is(pg_temp.q('a_owner', format($q$select public.phone_calls_search(%L, 'a')::text$q$, tests.tid('a'))), 'ERR:22023', 'S20 one character is refused');
select is(pg_temp.q('a_owner', format($q$select public.phone_calls_search(%L, 'one two three four five six seven')::text$q$, tests.tid('a'))), 'ERR:22023', 'S21 more than six words is refused');
select is(pg_temp.q('a_owner', format($q$select public.phone_calls_search(%L, 'silk', 'any', 'any', 26, 0)::text$q$, tests.tid('a'))), 'ERR:22023', 'S22 a page over 25 is refused');
select is(pg_temp.q('a_owner', format($q$select public.phone_calls_search(%L, 'silk', 'any', 'any', 10, 501)::text$q$, tests.tid('a'))), 'ERR:22023', 'S23 an offset over 500 is refused');
select is(pg_temp.q('a_owner', format($q$select public.phone_calls_search(%L, 'silk', 'bad', 'any', 10, 0)::text$q$, tests.tid('a'))), 'ERR:22023', 'S24 an unknown "who" is refused');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'calls.search'), (select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'calls.search' and new_values ? 'q_chars'), 'S25 every search left one audit entry with the length of the query');
select is((select count(*)::int from public.audit_events where tenant_id = tests.tid('a') and action = 'calls.search' and (new_values::text ilike '%silk%' or new_values::text ilike '%చీర%')), 0, 'S26 ... and never the words');
select is((select jsonb_array_length(pg_temp.s('a_owner', 'a', $$'okay'$$) -> 'items')), 1, 'S27 words from the English side of a plain call');
select is((select count(*)::int from pg_indexes where indexname = 'phone_calls_transcript_words_idx'), 1, 'S28 the index exists');
-- rate limit: twenty a minute per person
insert into public.audit_events (tenant_id, actor_user_id, actor_type, action, entity_type) select tests.tid('a'), tests.uid('a_owner'), 'user', 'calls.search', 'phone_call' from generate_series(1, 25);
select is(pg_temp.q('a_owner', format($q$select public.phone_calls_search(%L, 'silk')::text$q$, tests.tid('a'))), 'ERR:SM962', 'S29 the 21st search in a minute is refused (SM962)');
select is(pg_temp.q('a_admin', format($q$select (public.phone_calls_search(%L, 'silk') -> 'items')::text$q$, tests.tid('a'))) like 'ERR:%', false, 'S30 ... per person: another member is not affected');
select * from finish();
rollback;
