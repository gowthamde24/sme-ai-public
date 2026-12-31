-- ROLLBACK of migration 20261231998896_stops_in_every_form.sql. NOT a migration: run by hand on the planner's word. Order: 998897's rollback first (newest
-- first), then this. The API's wider stop list (optout.py) is independent and may stay. One transaction; it stops, and changes nothing, unless all three
-- functions are the 998896 forms.
begin;
set local lock_timeout = '5s';
do $$
declare
  v_core text := pg_get_functiondef('app.lead_intake_core(uuid, uuid, text, uuid, jsonb, boolean)'::regprocedure);
  v_er   text := pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure);
  v_new  constant text := $q$      if v_found then
        v_lead := app.contact_lead(p_tenant, v_contact.id,
                    case when app.text_is_only_a_stop(v_msg)
                               and coalesce((select l.audience_only from public.leads l where l.tenant_id = p_tenant and l.contact_id = v_contact.id and l.archived_at is null
                                              order by l.created_at desc, l.id desc limit 1), false)
                         then 'campaign' else p_tag end);   -- package 2: only a stop from a person on a campaign list: they stay hidden (contact_lead finds their lead, unchanged)$q$;
  v_old  constant text := $q$      if v_found then
        v_lead := app.contact_lead(p_tenant, v_contact.id, p_tag);$q$;
  v_blk  constant text := $b$  delete from workspace.enquiry_not_asking where tenant_id = r.tenant_id;   -- package 2: ids only
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'enquiry_not_asking.deleted', n);
$b$;
begin
  if position(v_new in v_core) = 0 or position(v_blk in v_er) = 0 or position('normalize(coalesce(p_text' in pg_get_functiondef('app.text_is_only_a_stop(text)'::regprocedure)) = 0 then
    raise exception 'lead_intake_core, erase_tenant or text_is_only_a_stop is not the 998896 form: nothing rolled back';
  end if;
  execute replace(v_core, v_new, v_old);
  execute replace(v_er, v_blk, '');
end $$;
create or replace function app.text_is_only_a_stop(p_text text) returns boolean
language sql
immutable
set search_path = ''
as $f$
  select lower(btrim(regexp_replace(coalesce(p_text, ''), '[[:punct:][:space:]]+', ' ', 'g'))) = any (array['stop', 'stop all', 'stop messages', 'stop messaging', 'stop sending', 'unsubscribe', 'opt out', 'optout', 'quit', 'remove me', 'do not message', 'dont message', 'dont send', 'बंद', 'बंद करो', 'बंद कीजिए', 'रोको', 'रुको', 'स्टॉप', 'स्टाप', 'मैसेज बंद करो', 'संदेश बंद करो', 'सदस्यता रद्द', 'अनसब्सक्राइब', 'ఆపండి', 'ఆపు', 'ఆపేయండి', 'స్టాప్', 'స్టాపు', 'మెసేజ్ ఆపండి', 'సందేశాలు ఆపండి', 'అన్‌సబ్‌స్క్రైబ్', 'ನಿಲ್ಲಿಸಿ', 'ನಿಲ್ಲಿಸು', 'ಸ್ಟಾಪ್', 'ಮೆಸೇಜ್ ನಿಲ್ಲಿಸಿ', 'ಸಂದೇಶ ನಿಲ್ಲಿಸಿ', 'band karo', 'band kijiye', 'ruko', 'message band karo', 'aapandi', 'aapu', 'message aapandi', 'nillisi', 'nillisu', 'message nillisi', 'reschedule', 'cancel'])
$f$;
commit;
