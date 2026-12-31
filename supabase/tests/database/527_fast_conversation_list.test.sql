-- Fast list (migration 20261231998893): public.conversation_list finds the page's chats first. Its answers are compared with the body of before (copied verbatim below as
-- fastlist.conversation_list_old, the live definition of 30 Dec 2026): the same rows, order, keys and values for every limit, page and person. Invented data only.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
update public.platform_flags set enabled = true where key = 'outbox_enabled';

create schema fastlist;
grant usage on schema fastlist to authenticated;
CREATE OR REPLACE FUNCTION fastlist.conversation_list_old(p_tenant_id uuid, p_limit integer DEFAULT 50, p_before timestamp with time zone DEFAULT NULL::timestamp with time zone)
 RETURNS jsonb
 LANGUAGE plpgsql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_now timestamptz := app.outbox_now();
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 100 then
    perform app.wa_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(x.j order by x.last_at desc, x.lead_id) from (
      select z.lead_id, z.last_at,
             jsonb_build_object(
               'lead_id', z.lead_id, 'contact_id', z.contact_id, 'name', z.name, 'company', z.company, 'phone', z.phone, 'last_at', z.last_at, 'last_direction', z.last_dir,
               'preview', left(z.preview, 120), 'last_inbound_at', z.last_in, 'window_open', coalesce(z.last_in > v_now - interval '24 hours', false),
               'window_expires_at', case when z.last_in > v_now - interval '24 hours' then z.last_in + interval '24 hours' end,
               'unread', z.ask_in is not null and z.ask_in > coalesce(greatest(z.read_at, (select max(p.sent_at) from integrations.wa_phone_messages p where p.tenant_id = p_tenant_id and p.lead_id = z.lead_id)), '-infinity'::timestamptz), 'stopped', z.suppressed,
               'channel', z.channel, 'last_by', z.last_by, 'reply_state', z.reply_state, 'goes_at', z.goes_at, 'hold_reason', z.hold_reason, 'last_kind', case when z.preview = '[message deleted]' then 'deleted' end,
               'customer_check', (select k.state from workspace.customer_checks k where k.tenant_id = p_tenant_id and k.contact_id = z.contact_id),
               'assistant_enabled', z.channel <> 'instagram' and z.assistant_enabled,
               'handled_by', case
                 when z.done_at is not null and z.done_at >= coalesce(greatest(z.ask_in, z.last_out), z.last_at) then 'done'
                 when z.channel = 'instagram' then case when z.asks then 'needs_you' else 'done' end   -- the assistant sends nothing on Instagram
                 when exists (select 1 from public.outbox_messages w where w.tenant_id = p_tenant_id and w.lead_id = z.lead_id and w.status = 'needs_approval') then 'needs_you'
                 when z.asks and app.wa_person_on_phone(p_tenant_id, z.lead_id, z.last_in - interval '4 hours') then 'needs_you'
                 when not z.assistant_enabled and z.asks then 'needs_you'
                 when not z.assistant_enabled then 'done'
                 else 'assistant' end) as j
        from (
          select l.id as lead_id, c.id as contact_id, c.full_name as name, co.name as company, c.phone, c.suppressed_at is not null as suppressed,
                 li.last_in, lo.last_out, st.last_read_at as read_at, coalesce(st.assistant_enabled, true) and not app.customer_assistant_off(l.tenant_id, l.id) as assistant_enabled, st.done_at,
                 greatest(li.last_in, lo.last_out) as last_at,
                 coalesce(li.channel, lo.channel) as channel, lo.by_word as last_by, lo.goes_at, lo.hold_reason,
                 case lo.state when 'sent' then 'sent' when 'needs_approval' then 'waiting_approval' when 'queued' then case when lo.goes_at is not null then 'waiting_morning' else 'waiting' end end as reply_state,
                 ak.ask_in, ak.ask_in is not null and (lo.last_out is null or ak.ask_in > lo.last_out) as asks,
                 case when li.last_in is not null and (lo.last_out is null or li.last_in > lo.last_out) then 'in' else 'out' end as last_dir,
                 case when li.last_in is not null and (lo.last_out is null or li.last_in > lo.last_out) then case when li.channel = 'whatsapp' and li.body = '[revoke]' then '[message deleted]' else li.body end else lo.body end as preview
            from public.leads l
            join public.contacts c on c.tenant_id = l.tenant_id and c.id = l.contact_id
            left join public.companies co on co.tenant_id = l.tenant_id and co.id = l.company_id
            left join integrations.wa_conversation_state st on st.tenant_id = l.tenant_id and st.lead_id = l.id
            left join lateral (select e.received_at as last_in, e.body, e.channel::text as channel from public.enquiries e
                                where e.tenant_id = l.tenant_id and e.lead_id = l.id and e.channel in ('whatsapp', 'instagram')
                                order by e.received_at desc, e.id desc limit 1) li on true
            left join lateral (select app.wa_last_ask(l.tenant_id, l.id, li.last_in) as ask_in) ak on true
            left join lateral (select o.last_out, o.body, o.channel, o.by_word, o.state, o.goes_at, o.hold_reason from (
                                 (select coalesce(m.sent_at, m.created_at) as last_out, m.body, 'whatsapp' as channel, m.id,
                                         case when m.status <> 'sent' then null when m.source = 'system' then 'system' when m.source = 'owner' or m.edited_by is not null then 'owner' else 'assistant' end as by_word, m.status::text as state, app.outbox_goes_at(m) as goes_at, app.outbox_hold_reason(m) as hold_reason
                                    from public.outbox_messages m
                                   where m.tenant_id = l.tenant_id and m.lead_id = l.id and m.status in ('sent', 'queued', 'needs_approval') order by coalesce(m.sent_at, m.created_at) desc, m.id desc limit 1)
                                 union all
                                 (select p.sent_at, coalesce(p.body, '[message deleted]'), 'whatsapp', p.id, 'phone', 'sent', null::timestamptz, null::text from integrations.wa_phone_messages p
                                   where p.tenant_id = l.tenant_id and p.lead_id = l.id order by p.sent_at desc, p.id desc limit 1)
                                 union all
                                 (select coalesce(r.sent_at, r.created_at), r.body, 'instagram', r.id, case when r.source = 'instagram_app' then 'phone' else 'owner' end, case when r.status = 'sent' then 'sent' else 'queued' end, null::timestamptz, null::text from integrations.instagram_replies r
                                   where r.tenant_id = l.tenant_id and r.lead_id = l.id and r.status <> 'failed' order by coalesce(r.sent_at, r.created_at) desc, r.id desc limit 1)
                               ) o order by o.last_out desc, o.id desc limit 1) lo on true
           where l.tenant_id = p_tenant_id and l.archived_at is null and c.erased_at is null and (li.last_in is not null or lo.last_out is not null)
        ) z
       where p_before is null or z.last_at < p_before
       order by z.last_at desc, z.lead_id
       limit p_limit
    ) x), '[]'::jsonb);
end;
$function$;
grant execute on function fastlist.conversation_list_old(uuid, integer, timestamptz) to authenticated;

create function pg_temp.q(p_user text, p_sql text) returns text language plpgsql as $$
begin perform tests.as_aal('aal1'); return tests.scalar_as(tests.uid(p_user), p_sql);
exception when others then return 'ERR:' || sqlstate; end $$;
create function pg_temp.call(p_fn text, p_user text, p_tenant text, p_limit int, p_before timestamptz) returns text language sql as $$
  select pg_temp.q(p_user, format('select %s(%L, %s, %L)::text', p_fn, tests.tid(p_tenant), p_limit, p_before)) $$;
create function pg_temp.old(p_user text, p_tenant text, p_limit int, p_before timestamptz default null) returns text language sql as $$
  select pg_temp.call('fastlist.conversation_list_old', p_user, p_tenant, p_limit, p_before) $$;
create function pg_temp.new(p_user text, p_tenant text, p_limit int, p_before timestamptz default null) returns text language sql as $$
  select pg_temp.call('public.conversation_list', p_user, p_tenant, p_limit, p_before) $$;
-- walk every page with next_before as the web does; 'same' when old and new agree on every page, else the first page that differs
create function pg_temp.walk(p_user text, p_tenant text, p_limit int) returns text language plpgsql as $$
declare a text; b text; bef timestamptz; n int := 0;
begin
  loop
    n := n + 1;
    a := pg_temp.old(p_user, p_tenant, p_limit, bef); b := pg_temp.new(p_user, p_tenant, p_limit, bef);
    if a is distinct from b then return 'page ' || n || ' differs'; end if;
    exit when a like 'ERR:%' or jsonb_array_length(a::jsonb) < p_limit or n > 200;
    bef := (a::jsonb -> -1 ->> 'last_at')::timestamptz;
  end loop;
  return 'same';
end $$;
create function pg_temp.ids(p_json text) returns text language sql as $$ select coalesce(string_agg(x ->> 'lead_id', ',' order by n), '') from jsonb_array_elements(p_json::jsonb) with ordinality t(x, n) $$;

create function pg_temp.chat(p_id text, p_name text default null) returns void language sql as $$
  insert into public.contacts (id, tenant_id, company_id, full_name, phone) values (tests.rid('c_' || p_id), tests.tid('a'), tests.rid('a_company'), coalesce(p_name, 'Person ' || p_id), '+0098' || lpad((('x' || substr(md5(p_id), 1, 7))::bit(28)::int)::text, 9, '0'));
  insert into public.leads (id, tenant_id, company_id, contact_id) values (tests.rid('l_' || p_id), tests.tid('a'), tests.rid('a_company'), tests.rid('c_' || p_id)) $$;
create function pg_temp.lead(p_id text) returns uuid language sql as $$ select tests.rid('l_' || p_id) $$;
create function pg_temp.inb(p_id text, p_at timestamptz, p_channel text default 'whatsapp', p_body text default 'A question') returns void language sql as $$
  insert into public.enquiries (id, tenant_id, lead_id, contact_id, channel, received_at, body) values (gen_random_uuid(), tests.tid('a'), tests.rid('l_' || p_id), tests.rid('c_' || p_id), p_channel::public.enquiry_channel, p_at, p_body) $$;
create function pg_temp.out(p_id text, p_at timestamptz, p_status text, p_sent timestamptz default null) returns void language plpgsql as $$
declare m uuid := gen_random_uuid();
begin
  insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by, source, created_at)
  values (m, tests.tid('a'), tests.rid('l_' || p_id), tests.rid('c_' || p_id), 'whatsapp', 'Our reply', 'en', 'info', 'needs_approval', 'category_other', md5(m::text) || md5(m::text || 'x'), tests.uid('a_owner'), 'assistant', p_at);
  if p_status in ('queued', 'sent', 'blocked', 'failed') then
    update public.outbox_messages set status = case when p_status = 'blocked' then 'blocked' else 'queued' end, decided_by = tests.uid('a_owner'), decided_at = p_at where id = m;
  end if;
  if p_status = 'failed' then
    update public.outbox_messages set status = 'failed', failure_code = 'rejected' where id = m;
  end if;
  if p_status = 'sent' then
    update public.outbox_messages set status = 'sent', sent_at = coalesce(p_sent, p_at), adapter = 'fake', adapter_message_id = 'x' || m where id = m;
  end if;
end $$;
create function pg_temp.phone(p_id text, p_at timestamptz) returns void language sql as $$
  insert into integrations.wa_phone_messages (tenant_id, lead_id, contact_id, phone_hmac, wamid, kind, body, sent_at) values (tests.tid('a'), tests.rid('l_' || p_id), tests.rid('c_' || p_id), md5(p_id) || md5(p_id || 'y'), 'pw.' || p_id || extract(epoch from p_at), 'text', 'From the phone', p_at) $$;
create function pg_temp.ig(p_id text, p_at timestamptz, p_status text default 'sent') returns void language sql as $$
  insert into integrations.instagram_replies (tenant_id, lead_id, contact_id, body, source, status, created_at, sent_at, failure)
  values (tests.tid('a'), tests.rid('l_' || p_id), tests.rid('c_' || p_id), 'Reply on Instagram', 'owner', p_status, p_at, case when p_status = 'sent' then p_at + interval '1 second' end, case when p_status = 'failed' then 'window_closed' end) $$;

-- A. closed as before: an empty workspace, a member of another workspace, a role without access
select is(pg_temp.new(u || '_owner', u, 50), pg_temp.old(u || '_owner', u, 50), 'A1 before our chats exist: the same as before in ' || u) from unnest(array['a', 'b']) u;
create temp table base as select jsonb_array_length(pg_temp.old('a_owner', 'a', 100)::jsonb) n;
select is(pg_temp.new(u, 'a', 50), pg_temp.old(u, 'a', 50), 'A3 refused exactly as before: ' || u) from unnest(array['a_viewer', 'b_owner', 'b_admin', 'b_sales']) u;
select is(pg_temp.new('a_viewer', 'a', 50) like 'ERR:%', true, 'A4 and it is a refusal');
select is(pg_temp.new('a_owner', 'a', l), pg_temp.old('a_owner', 'a', l), 'A5 a limit out of range is refused as before: ' || l) from unnest(array[0, 101]) l;

-- the workspace: every kind of chat
select pg_temp.chat(k) from unnest(array['wa', 'insta', 'phone', 'igr', 'igfail', 'wait', 'held', 'blocked', 'arch', 'erased', 'tie1', 'tie2', 'split', 'mixed', 'revoked', 'sentlate', 'quiet', 'outfail', 'mailonly']) k;
select pg_temp.inb('wa', timestamptz '2026-10-05 10:00+05:30');
select pg_temp.inb('insta', timestamptz '2026-10-05 10:05+05:30', 'instagram');
select pg_temp.phone('phone', timestamptz '2026-10-05 10:10+05:30');
select pg_temp.ig('igr', timestamptz '2026-10-05 10:15+05:30');
select pg_temp.ig('igfail', timestamptz '2026-10-05 10:20+05:30', 'failed');                  -- only a failed reply: not a chat in the list
select pg_temp.out('wait', timestamptz '2026-10-05 10:25+05:30', 'needs_approval');
select pg_temp.out('held', timestamptz '2026-10-05 10:30+05:30', 'queued');
select pg_temp.out('blocked', timestamptz '2026-10-05 10:35+05:30', 'blocked');                -- only a declined draft: not a chat in the list
select pg_temp.inb('arch', timestamptz '2026-10-05 10:40+05:30');
update public.leads set archived_at = now() where id = pg_temp.lead('arch');
select pg_temp.inb('erased', timestamptz '2026-10-05 10:45+05:30');
select set_config('app.retention_tenant', tests.tid('a')::text, true);   -- as a retention run does: only an erasure may mark a contact erased
update public.contacts set erased_at = now(), archived_at = now() where id = tests.rid('c_erased');
select set_config('app.retention_tenant', '', true);
select pg_temp.inb('tie1', timestamptz '2026-10-05 10:50+05:30'), pg_temp.inb('tie2', timestamptz '2026-10-05 10:50+05:30');   -- the same instant: lead_id decides
-- one lead, its sources at different times: an enquiry at 11:00, our reply sent at 11:20 (created 11:10)
select pg_temp.inb('split', timestamptz '2026-10-05 11:00+05:30');
select pg_temp.out('split', timestamptz '2026-10-05 11:10+05:30', 'sent', timestamptz '2026-10-05 11:20+05:30');
select pg_temp.inb('mixed', timestamptz '2026-10-05 09:00+05:30'), pg_temp.phone('mixed', timestamptz '2026-10-05 09:30+05:30'), pg_temp.ig('mixed', timestamptz '2026-10-05 09:40+05:30'), pg_temp.out('mixed', timestamptz '2026-10-05 09:50+05:30', 'sent');
select pg_temp.inb('revoked', timestamptz '2026-10-05 08:00+05:30'), pg_temp.inb('revoked', timestamptz '2026-10-05 08:05+05:30', 'whatsapp', '[revoke]');
select pg_temp.out('sentlate', timestamptz '2026-10-04 22:00+05:30', 'sent', timestamptz '2026-10-05 11:30+05:30');   -- held overnight: shown at its send time
-- 'quiet' has no message at all: not a chat
select pg_temp.out('outfail', timestamptz '2026-10-05 11:40+05:30', 'failed');                -- only a FAILED message of ours: not a chat in the list
select pg_temp.inb('mailonly', timestamptz '2026-10-05 11:45+05:30', 'email');              -- only an e-mail enquiry: not a chat in the list
insert into integrations.wa_conversation_state (tenant_id, lead_id, last_read_at) values (tests.tid('a'), pg_temp.lead('wa'), timestamptz '2026-10-05 09:00+05:30'), (tests.tid('a'), pg_temp.lead('mixed'), timestamptz '2026-10-05 12:00+05:30');
-- and 40 more, every few minutes over two days
select pg_temp.chat('n' || i) from generate_series(1, 40) i;
select pg_temp.inb('n' || i, timestamptz '2026-10-03 08:00+05:30' + i * interval '73 minutes') from generate_series(1, 40) i;
select pg_temp.out('n' || i, timestamptz '2026-10-03 08:00+05:30' + i * interval '73 minutes' + interval '5 minutes', case when i % 3 = 0 then 'sent' when i % 3 = 1 then 'queued' else 'needs_approval' end) from generate_series(1, 40) i where i % 2 = 0;

-- B. the same answers as before
select is(pg_temp.walk('a_owner', 'a', l), 'same', 'B1 every page the same as before, limit ' || l) from unnest(array[1, 2, 3, 7, 20, 50, 100]) l;
select is(pg_temp.walk(u, 'a', 5), 'same', 'B2 the same for ' || u) from unnest(array['a_admin', 'a_sales']) u;
select is(pg_temp.new('a_owner', 'a', 100), pg_temp.old('a_owner', 'a', 100), 'B3 a limit above the number of chats: all of them, as before');
select is(jsonb_array_length(pg_temp.new('a_owner', 'a', 100)::jsonb), (select n from base) + 52, 'B4 that is our 52 chats more (not: a failed reply only, a declined draft only, a failed message only, an e-mail only, archived, erased, no message)');
select is(pg_temp.new('a_owner', 'a', 50, null), pg_temp.old('a_owner', 'a', 50, null), 'B5 p_before null: the newest page, as before');
select is(position(pg_temp.lead(k)::text in pg_temp.new('a_owner', 'a', 100)), 0, 'B6 not listed: ' || k) from unnest(array['igfail', 'blocked', 'arch', 'erased', 'quiet', 'outfail', 'mailonly']) k;
select is(pg_temp.ids(pg_temp.new('a_owner', 'a', 2, timestamptz '2026-10-05 11:31+05:30')), pg_temp.lead('sentlate') || ',' || pg_temp.lead('split'), 'B7 the newest first: a reply sent late counts at its send time');
select is(position(pg_temp.lead('tie1')::text in pg_temp.ids(pg_temp.new('a_owner', 'a', 100))) < position(pg_temp.lead('tie2')::text in pg_temp.ids(pg_temp.new('a_owner', 'a', 100))),
          pg_temp.lead('tie1') < pg_temp.lead('tie2'), 'B8 two chats at the same instant: ordered by lead id, as before');

-- C. p_before between two sources of one lead
select is(pg_temp.new('a_owner', 'a', 50, timestamptz '2026-10-05 11:15+05:30'), pg_temp.old('a_owner', 'a', 50, timestamptz '2026-10-05 11:15+05:30'), 'C1 before 11:15: the same as before');
select is(position(pg_temp.lead('split')::text in pg_temp.new('a_owner', 'a', 50, timestamptz '2026-10-05 11:15+05:30')), 0, 'C2 the lead whose reply went at 11:20 is not on that page (its last message is newer)');
select is(position(pg_temp.lead('split')::text in pg_temp.new('a_owner', 'a', 50, timestamptz '2026-10-05 11:25+05:30')) > 0, true, 'C3 but before 11:25 it is');
select is(pg_temp.new('a_owner', 'a', 50, p), pg_temp.old('a_owner', 'a', 50, p), 'C4 the same as before, before ' || p)
  from unnest(array[timestamptz '2026-10-05 10:50+05:30', timestamptz '2026-10-05 10:50:00.000001+05:30', timestamptz '2026-10-05 09:45+05:30', timestamptz '2026-10-03 12:00+05:30', timestamptz '2026-10-01 00:00+05:30']) p;
select is(pg_temp.new('a_owner', 'a', 50, timestamptz '2020-01-02 00:00+05:30'), '[]', 'C5 before every message: empty, as an empty workspace');

-- D. the function itself: signature, security, settings and grants unchanged
select is((select md5(prosrc) from pg_proc where oid = 'fastlist.conversation_list_old(uuid,integer,timestamptz)'::regprocedure), '99672d35432a25fc9b4d247f701f15aa', 'D1 the copy of before is the live body of 30 Dec (md5)');
select is((select prosecdef::text || ' ' || provolatile::text || ' ' || proconfig::text || ' ' || pg_get_userbyid(proowner) from pg_proc where oid = 'public.conversation_list(uuid,integer,timestamptz)'::regprocedure),
          'true s {"search_path=\"\""} postgres', 'D2 SECURITY DEFINER, STABLE, only search_path set (no statement_timeout), owner postgres');
select is(has_function_privilege('authenticated', 'public.conversation_list(uuid,integer,timestamptz)', 'execute'), true, 'D2b members (authenticated) may call it, as before');
select is((select count(*) from pg_proc p, aclexplode(p.proacl) a where p.oid = 'public.conversation_list(uuid,integer,timestamptz)'::regprocedure and a.grantee = 0), 0::bigint, 'D2c not granted to PUBLIC');
select is(has_function_privilege('anon', 'public.conversation_list(uuid,integer,timestamptz)', 'execute'), false, 'D3 not for anon');
select is((select pg_get_function_result(oid) || ' ' || pg_get_function_arguments(oid) from pg_proc where oid = 'public.conversation_list(uuid,integer,timestamptz)'::regprocedure),
          'jsonb p_tenant_id uuid, p_limit integer DEFAULT 50, p_before timestamp with time zone DEFAULT NULL::timestamp with time zone', 'D4 the same signature and defaults');

select * from finish();
rollback;
