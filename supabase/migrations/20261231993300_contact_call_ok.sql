-- "Talk to us": the person's own agreement to be phoned about their message (owner, 30 Nov 2026). An optional box, never ticked for them; kept with the message (its time is the message's time, its wording the notice version the page showed)
-- and shown to staff. Without a phone number there is nothing to agree to. The old eight-argument door is replaced (a caller that sends no answer means "no").
alter table privacy.contact_requests add column call_ok boolean not null default false;
drop function public.contact_submit(text, text, text, text, text, text, text, text);

create function public.contact_submit(p_name text, p_phone text, p_email text, p_business_kind text, p_good_time text, p_sells text, p_terms_version text, p_notice_version text, p_call_ok boolean default false) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_phone text := nullif(btrim(coalesce(p_phone, '')), '');
  v_email text := nullif(lower(btrim(coalesce(p_email, ''))), '');
  v_first privacy.contact_requests;
  v_ref text;
begin
  if p_name is null or btrim(p_name) = '' or (v_phone is null and v_email is null) or p_terms_version is null or p_notice_version is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  delete from privacy.contact_requests where created_at < now() - interval '12 months';
  select * into v_first from privacy.contact_requests c
   where c.created_at > now() - interval '10 minutes' and ((v_email is not null and c.email = v_email) or (v_phone is not null and c.phone = v_phone)) order by c.created_at limit 1;
  if found then
    return jsonb_build_object('status', 'duplicate', 'reference', v_first.reference);
  end if;
  if (select count(*) from privacy.contact_requests c where c.created_at > now() - interval '1 day') >= 500 then
    return jsonb_build_object('status', 'busy');
  end if;
  v_ref := 'TQ-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 8));
  insert into privacy.contact_requests (reference, name, phone, email, business_kind, good_time, sells, terms_version, notice_version, call_ok)
  values (v_ref, btrim(p_name), v_phone, v_email, nullif(btrim(coalesce(p_business_kind, '')), ''), nullif(btrim(coalesce(p_good_time, '')), ''), nullif(btrim(coalesce(p_sells, '')), ''), p_terms_version, p_notice_version, coalesce(p_call_ok, false) and v_phone is not null);
  return jsonb_build_object('status', 'received', 'reference', v_ref);
end $$;
revoke all on function public.contact_submit(text, text, text, text, text, text, text, text, boolean) from public;
grant execute on function public.contact_submit(text, text, text, text, text, text, text, text, boolean) to anon, authenticated;

create or replace function public.admin_contact_requests(p_limit integer default 50) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare v_staff admin.staff;
begin
  v_staff := admin.staff_check(array['owner', 'support']);
  perform admin.log(v_staff.user_id, 'list', null, null, null, null, 'business', null, false);
  return jsonb_build_object('items', coalesce((select jsonb_agg(jsonb_build_object('reference', x.reference, 'name', x.name, 'phone', x.phone, 'email', x.email, 'business_kind', x.business_kind, 'good_time', x.good_time,
                                                                                    'sells', x.sells, 'call_ok', x.call_ok, 'terms_version', x.terms_version, 'created_at', x.created_at) order by x.created_at desc)
                                               from (select * from privacy.contact_requests c order by c.created_at desc limit least(greatest(coalesce(p_limit, 50), 1), 200)) x), '[]'::jsonb));
end $$;
