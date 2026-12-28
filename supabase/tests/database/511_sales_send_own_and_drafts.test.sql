-- Migration 20261231998863 (owner, 28 Dec 2026): Sales also approves, edits and rejects single chat messages of a person or of the assistant; system rows (campaign reminders,
-- order updates) and payment requests stay Owner/Admin; a Viewer and another workspace never; the person who decided is recorded; a second approve changes nothing.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();

create function pg_temp.pin(p_instant timestamptz) returns void language plpgsql as $fn$
begin
  execute format('create or replace function app.outbox_now() returns timestamptz language sql stable security definer set search_path = '''' as $b$ select timestamptz %L $b$', p_instant::text);
end $fn$;
create function pg_temp.sc(p_user text, p_sql text, p_aal text default 'aal2') returns text language plpgsql as $$
begin perform tests.as_aal(p_aal); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate;
end $$;
create function pg_temp.j(p_json text, p_key text) returns text language sql as $$ select case when p_json like 'ERR:%' then p_json else (p_json::jsonb) ->> p_key end $$;
create function pg_temp.h(p text) returns text language sql immutable as $$ select md5(p) || md5(p || 'x') $$;
create function pg_temp.mk(p_label text) returns void language plpgsql as $$
begin
  insert into public.contacts (id, tenant_id, company_id, full_name, phone)
  values (tests.rid(p_label || '_c'), tests.tid('a'), tests.rid('a_company'), 'Contact ' || p_label, '+00 9' || lpad((abs(hashtext(p_label)) % 100000)::text, 5, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid(p_label), tests.tid('a'), tests.rid('a_company'), tests.rid(p_label || '_c'));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_contact_keys(%L, %L::jsonb)$q$, tests.rid(p_label || '_c'), jsonb_build_object('version', 1, 'phone', pg_temp.h(p_label || '_p'))::text));
  perform tests.scalar_as(tests.uid('a_owner'), format($q$select public.record_consent(%L, %L, 'whatsapp', 'granted', 'explicit_consent', 'web_form', 'form:998863')$q$, tests.tid('a'), tests.rid(p_label || '_c')));
end $$;
create function pg_temp.sub(p_msg text, p_lead text, p_text text, p_source text, p_cat text default 'info', p_user text default 'a_owner') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.outbox_submit(%L, %L, %L, 'whatsapp', %L, 'en', %L, %L, false, false, '{}'::uuid[], false, null)$q$,
                                   tests.rid(p_msg), tests.tid('a'), tests.rid(p_lead), p_text, p_cat, p_source)) $$;
create function pg_temp.decide(p_user text, p_msg text, p_what text, p_aal text default 'aal2', p_tenant text default 'a') returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.outbox_decide(%L, %L, %L)$q$, tests.tid(p_tenant), tests.rid(p_msg), p_what), p_aal) $$;
create function pg_temp.edit(p_user text, p_msg text) returns text language sql as $$
  select pg_temp.sc(p_user, format($q$select public.outbox_edit(%L, %L, 'The silk saree is Rs 11,500 today.')$q$, tests.tid('a'), tests.rid(p_msg)), 'aal1') $$;
create function pg_temp.mst(p_msg text) returns text language sql as $$ select status || '/' || reason from public.outbox_messages where id = tests.rid(p_msg) $$;
create function pg_temp.by(p_msg text) returns uuid language sql as $$ select decided_by from public.outbox_messages where id = tests.rid(p_msg) $$;

update public.platform_flags set enabled = true where key = 'outbox_enabled';
select pg_temp.pin('2026-10-05 14:00:00+05:30');
select pg_temp.mk('l1'); select pg_temp.mk('l2'); select pg_temp.mk('l3'); select pg_temp.mk('l4'); select pg_temp.mk('l5'); select pg_temp.mk('l6');

-- a person's own words with a price: Sales' send waits, Sales' own approval lets it go, the history names Sales
select is(pg_temp.j(pg_temp.sub('t1', 'l1', 'The Kanchi silk is Rs 12,000.', 'owner', 'info', 'a_sales'), 'status'), 'needs_approval', 'S0: Sales'' own words with a price are held by the policy');
select is(pg_temp.j(pg_temp.decide('a_sales', 't1', 'approve'), 'status'), 'queued', 'S1: Sales approves a message of a person');
select is(pg_temp.mst('t1'), 'queued/owner_approved', 'S2: queued, owner_approved');
select is(pg_temp.by('t1'), tests.uid('a_sales'), 'S3: the history names the Sales person who approved it');
select ok(pg_temp.decide('a_sales', 't1', 'approve') like 'ERR:%', 'S4: a second approve (a double press) changes nothing');
select is(pg_temp.mst('t1'), 'queued/owner_approved', 'S5: still one queued message');

-- the assistant's draft: Sales edits, approves or rejects it
select is(pg_temp.j(pg_temp.sub('t2', 'l2', 'Our silk sarees start at Rs 3,000.', 'assistant'), 'status'), 'needs_approval', 'D0: the assistant''s draft with a price waits');
select ok(pg_temp.edit('a_sales', 't2') not like 'ERR:%', 'D1: Sales edits the assistant''s draft');
select ok((select body from public.outbox_messages where id = tests.rid('t2')) like 'The silk saree is Rs 11,500 today.%', 'D2: the new words are kept (the first-message line stays below them)');
select is(pg_temp.decide('a_sales', 't2', 'approve', 'aal1'), 'ERR:SM306', 'D2b: Sales who turned on a second factor passes it to approve, as an Owner does');
select is(pg_temp.j(pg_temp.decide('a_sales', 't2', 'approve'), 'status'), 'queued', 'D3: Sales approves the assistant''s draft');
select is(pg_temp.j(pg_temp.sub('t3', 'l3', 'Our cotton sarees start at Rs 900.', 'assistant'), 'status'), 'needs_approval', 'D4: another draft');
select is(pg_temp.j(pg_temp.decide('a_sales', 't3', 'reject'), 'status'), 'blocked', 'D5: Sales rejects it');
select is(pg_temp.mst('t3'), 'blocked/owner_rejected', 'D6: blocked, owner_rejected');

-- a payment request (order_status) and a campaign reminder (system): Owner/Admin only
select is(pg_temp.j(pg_temp.sub('t4', 'l4', 'Please pay Rs 5,000 for order 12: https://pay.example/x', 'owner', 'order_status'), 'status'), 'needs_approval', 'P0: a payment request waits');
select is(pg_temp.decide('a_sales', 't4', 'approve'), 'ERR:42501', 'P1: Sales cannot approve a payment request');
select is(pg_temp.edit('a_sales', 't4'), 'ERR:42501', 'P2: nor edit it');
select is(pg_temp.decide('a_sales', 't4', 'reject'), 'ERR:42501', 'P3: nor reject it');
select is(pg_temp.j(pg_temp.decide('a_admin', 't4', 'approve', 'aal2'), 'status'), 'queued', 'P4: the Admin approves it');
select is(pg_temp.j(pg_temp.sub('t5', 'l5', 'We promise a free blouse with every saree.', 'assistant'), 'status'), 'needs_approval', 'C0: a held message');
set local session_replication_role = replica;   -- the row guard allows only state changes: the test makes the row a campaign's reminder directly
update public.outbox_messages set source = 'system', category = 'campaign_reminder' where id = tests.rid('t5');
set local session_replication_role = origin;
select is(pg_temp.decide('a_sales', 't5', 'approve'), 'ERR:42501', 'C1: Sales cannot approve a campaign reminder');
select is(pg_temp.edit('a_sales', 't5'), 'ERR:42501', 'C2: nor edit it');
select is(pg_temp.j(pg_temp.decide('a_owner', 't5', 'approve', 'aal2'), 'status'), 'queued', 'C3: the Owner approves it');

-- never: a Viewer, another workspace
select is(pg_temp.j(pg_temp.sub('t6', 'l6', 'Our price is Rs 4,000.', 'assistant'), 'status'), 'needs_approval', 'V0: a held draft');
select is(pg_temp.decide('a_viewer', 't6', 'approve'), 'ERR:42501', 'V1: a Viewer cannot approve');
select is(pg_temp.edit('a_viewer', 't6'), 'ERR:42501', 'V2: nor edit');
select is(pg_temp.decide('b_owner', 't6', 'approve', 'aal2'), 'ERR:42501', 'V3: another workspace''s Owner cannot');
select is(pg_temp.mst('t6'), 'needs_approval/money', 'V4: it still waits');
select * from finish();
rollback;
