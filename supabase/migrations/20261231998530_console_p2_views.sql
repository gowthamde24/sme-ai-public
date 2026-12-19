-- Staff console P2-A "More views of a business" (19 Dec 2026): ONE read-only staff read, public.admin_business_more(tenant, access), for the console's extra tabs of a business.
--   * Owner or support (the roles of every read under the 15-minute profile grant; finance can never open a profile grant, so a finance call is refused either way). It needs the grant
--     (admin.require_access: none gives SM944) and writes ONE admin.log 'read' row that the shop does not see. NOT STABLE: it calls admin.staff_check and admin.log (test 402).
--   * Groups (each list at most 50 rows, people at most 200, newest first): voices, pronunciations, jobs, employees, knowledge, imports, exports, marketing_consent, push, live_takeover.
--     Closed words, ids, counts and dates only. Never an e-mail address, a phone number, a name of a person, a token, an endpoint or a message.
--   * knowledge reuses the counts of public.phone_assistant_knows: its body moves into app.phone_assistant_knows_counts(tenant), which the shop's function now calls after its own
--     membership check (the shop's answer is unchanged).
-- No table, no column, no CHECK changes. Way back: drop public.admin_business_more; put back public.phone_assistant_knows of 20261231989300 (then drop app.phone_assistant_knows_counts).

-- ------------------------------------------------------------------------------------------------------------------------------ the phone assistant's knowledge counts, shared
-- the body of public.phone_assistant_knows (20261231989300) without the membership check: callers prove their own right first
create function app.phone_assistant_knows_counts(p_tenant_id uuid) returns jsonb language plpgsql stable set search_path = '' as
$$
declare
  v_notes text;
begin
  select a.notes into v_notes from public.assistant_context_versions a where a.tenant_id = p_tenant_id order by a.version desc limit 1;
  return jsonb_build_object(
    'price_rows', jsonb_array_length(app.phone_exact_prices(p_tenant_id, 1000)),
    'catalogue_items', (select count(*) from public.catalogue_items c where c.tenant_id = p_tenant_id and c.active),
    'faq_answers', (select count(*) from public.job_faqs f where f.tenant_id = p_tenant_id),
    'notes_lines', (select count(*) from unnest(string_to_array(coalesce(v_notes, ''), E'\n')) l where btrim(l) <> ''),
    'has_hours', exists (select 1 from public.assistant_settings s where s.tenant_id = p_tenant_id));
end $$;
revoke all on function app.phone_assistant_knows_counts(uuid) from public, anon, authenticated, service_role;

create or replace function public.phone_assistant_knows(p_tenant_id uuid) returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or p_tenant_id is null or not app.is_tenant_member(p_tenant_id) then
    perform app.phone_error('deny');
  end if;
  return app.phone_assistant_knows_counts(p_tenant_id);
end $$;
revoke all on function public.phone_assistant_knows(uuid) from public, anon;
grant execute on function public.phone_assistant_knows(uuid) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ more views of one business
create function public.admin_business_more(p_tenant_id uuid, p_access_id uuid) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_voice jsonb;
  v_langs text[];
  v_out   jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.require_access(v_staff.user_id, p_tenant_id, p_access_id);
  v_voice := app.call_voice_json(p_tenant_id);
  v_langs := coalesce((select p.languages from workspace.profiles p where p.tenant_id = p_tenant_id), '{}'::text[]);

  select jsonb_build_object(
    -- the assistant's voice: the workspace's gender (one switch for every language), and per language the chosen catalogue voice (null = that gender's default voice);
    -- every language the business speaks or has a choice for
    'voices', jsonb_build_object(
      'gender', v_voice -> 'gender',
      'languages', to_jsonb(v_langs),
      'per_language', coalesce((select jsonb_agg(jsonb_build_object('language', l.language, 'voice_id', v_voice -> 'choices' ->> l.language, 'gender', v_voice -> 'gender') order by l.language)
                                  from (select unnest(v_langs) as language union select jsonb_object_keys(v_voice -> 'choices')) l), '[]'::jsonb)),
    -- the owner's pronunciation words: the shop's own list shows each word plainly, so the word is shown, unless it looks like a phone number or an address (then null)
    'pronunciations', jsonb_build_object(
      'count', (select count(*) from workspace.pronunciation_words w where w.workspace_id = p_tenant_id),
      'items', coalesce((select jsonb_agg(jsonb_build_object('id', w.id, 'created_at', w.created_at, 'language', w.language, 'source', w.source,
                                                             'word', case when w.word ~ '@' or char_length(regexp_replace(w.word, '[^0-9]', '', 'g')) >= 5 then null else w.word end)
                                          order by w.created_at desc, w.id)
                           from (select * from workspace.pronunciation_words x where x.workspace_id = p_tenant_id order by x.created_at desc, x.id limit 50) w), '[]'::jsonb)),
    -- the AI Team jobs are computed in the API (app/jobs/listing.py); these are the database facts it reads: standing rules on/off (and why off), campaigns and offers by status, plans by status
    'jobs', jsonb_build_object(
      'outreach_rules', jsonb_build_object(
        'active', (select count(*) from public.outreach_rules r where r.tenant_id = p_tenant_id and r.active),
        'paused', (select count(*) from public.outreach_rules r where r.tenant_id = p_tenant_id and not r.active),
        'paused_reasons', coalesce((select jsonb_object_agg(x.reason, x.n) from (select coalesce(r.paused_reason, 'none') as reason, count(*) as n from public.outreach_rules r
                                                                                 where r.tenant_id = p_tenant_id and not r.active group by 1) x), '{}'::jsonb)),
      'campaigns', coalesce((select jsonb_object_agg(x.status, x.n) from (select c.status, count(*) as n from public.campaigns c where c.tenant_id = p_tenant_id group by 1) x), '{}'::jsonb),
      'offers', coalesce((select jsonb_object_agg(x.status, x.n) from (select c.status, count(*) as n from public.campaigns c where c.tenant_id = p_tenant_id and c.kind = 'offer' group by 1) x), '{}'::jsonb),
      'tasks', coalesce((select jsonb_object_agg(x.status, x.n) from (select t.status, count(*) as n from public.tasks t where t.tenant_id = p_tenant_id group by 1) x), '{}'::jsonb)),
    -- the people of the business: no e-mail, no name. active = the login exists, is not deleted and is not banned
    'employees', coalesce((select jsonb_agg(jsonb_build_object('user_id', m.user_id, 'role', m.role, 'joined_at', m.created_at,
                                                               'active', u.id is not null and u.deleted_at is null and (u.banned_until is null or u.banned_until <= now()))
                                            order by m.created_at desc, m.user_id)
                             from (select x.user_id, x.role, x.created_at from public.memberships x where x.tenant_id = p_tenant_id order by x.created_at desc, x.user_id limit 200) m
                             left join auth.users u on u.id = m.user_id), '[]'::jsonb),
    -- what the phone assistant knows, as counts (the shop's own readiness counts) plus the live rows of its sell lists
    'knowledge', (app.phone_assistant_knows_counts(p_tenant_id) - 'has_hours')
                 || jsonb_build_object('sell_list_rows', (select count(*) from public.sell_list_rows s where s.tenant_id = p_tenant_id and s.removed_at is null)),
    -- the last 20 import runs: customer, stock and student files (integrations.import_jobs), lead files and pasted lists (public.lead_intakes, one run per import id; the automatic
    -- Google Sheet and IndiaMART pulls are not imports), and the first lead imports (public.import_batches)
    'imports', coalesce((select jsonb_agg(jsonb_build_object('id', i.id, 'kind', i.kind, 'status', i.status, 'rows', i.rows, 'created_at', i.created_at) order by i.created_at desc, i.id)
                           from (select * from (
                                   select j.id, j.kind, j.status, j.rows_total as rows, j.created_at from integrations.import_jobs j where j.tenant_id = p_tenant_id
                                   union all
                                   select l.import_id, 'leads_' || min(l.kind), 'completed', sum(l.rows_read)::integer, min(l.created_at) from public.lead_intakes l
                                    where l.tenant_id = p_tenant_id and l.kind in ('file', 'paste', 'vcard') group by l.import_id
                                   union all
                                   select b.id, 'leads_csv', 'completed', b.row_count, b.created_at from public.import_batches b where b.tenant_id = p_tenant_id) u
                                 order by u.created_at desc, u.id limit 20) i), '[]'::jsonb),
    -- the last 20 exports of the business's data (a person's own export is theirs, not the business's)
    'exports', coalesce((select jsonb_agg(jsonb_build_object('id', e.id, 'status', e.status, 'created_at', e.requested_at) order by e.requested_at desc, e.id)
                           from (select * from privacy.data_exports x where x.tenant_id = p_tenant_id order by x.requested_at desc, x.id limit 20) e), '[]'::jsonb),
    -- marketing consent of the business's customers (erased customers are not counted)
    'marketing_consent', (select jsonb_build_object('granted', count(*) filter (where c.marketing_consent = 'granted'), 'withdrawn', count(*) filter (where c.marketing_consent = 'withdrawn'),
                                                    'unknown', count(*) filter (where c.marketing_consent = 'unknown'))
                            from public.contacts c where c.tenant_id = p_tenant_id and c.erased_at is null),
    -- web-push: the devices of the business's members (a device is its person's, so a person in two businesses counts in both); last_at = the last push delivered
    'push', (select jsonb_build_object('subscriptions', count(*), 'last_at', max(s.last_success_at))
               from notify.push_subscriptions s where s.user_id in (select m.user_id from public.memberships m where m.tenant_id = p_tenant_id)),
    -- the live take-over switch, as the shop's own settings read it (public.call_takeover_get)
    'live_takeover', app.call_takeover_json(p_tenant_id))
    into v_out;
  perform admin.log(v_staff.user_id, 'read', p_tenant_id, 'profile', null, null, 'business', p_tenant_id::text, false);
  return v_out;
end $$;
revoke all on function public.admin_business_more(uuid, uuid) from public, anon;
grant execute on function public.admin_business_more(uuid, uuid) to authenticated;
