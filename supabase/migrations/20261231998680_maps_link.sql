-- The shop's GOOGLE MAPS LINK (22 Dec 2026, owner request): the Owner saves the link of the shop on Google Maps next to the street address (Settings > About my business), and the WhatsApp assistant shares it
-- when a customer clearly asks where the shop is (the reply is FIXED words built by code with this saved link; a link written by the model is still refused, app/autoreply/drafter.py).
-- Additive:
--   * workspace.profiles.maps_url (null allowed). The CHECK is the rule, the API checks the same pattern first (app/workspace/maps_link.py, 422 maps_url_invalid): https only, at most 500 characters, no space,
--     no user:password@, no port, no path starting with Google's redirect (/url), no /./ or /../ step (also encoded), no %25; a place link's own data (%2F, encoded spaces, letters of any language) is accepted; and only these: maps.app.goo.gl, maps.google.com (any path), goo.gl/maps..., www.google.com/maps... and google.com/maps..., g.co/kgs... .
--   * app.workspace_business_json: carries maps_url ONLY when it is set (an API without the field never meets the key: release order).
--   * public.workspace_business_set (Owner only, as before): accepts the key maps_url; null clears it; anything the CHECK refuses is 'invalid' (22023). Audited by key, as every other field.
--     Both are PATCHES of the live definitions with exactly-once anchors (as 20261231998615), not copies.
--   * public.scheduler_shop_place(tenant): the registered scheduler account only, one workspace: the name, town, street address, the saved link and the assistant's hours (the same columns the phone fact pack reads).
-- Who can read the link: any member of the workspace (GET /workspace/profile), the scheduler account (for the fixed WhatsApp reply). Who can write it: the workspace's Owner only.
--   * public.phone_fact_pack (the CALL's pack, scheduler only, as before): a new key `place` {name, address_line, area, town}, only when an address line or a town is saved, so a call can say the address and
--     the name to search on Google Maps. The link itself is NEVER in the call's pack (a call never reads a link aloud). A PATCH of the live definition on its own anchor (the start of the final return),
--     which leaves the hours select, the guard line and the end of the return line (patched by other branches) as they are.
-- Way back: drop public.scheduler_shop_place; re-run the 20261231640000 definitions of app.workspace_business_json and public.workspace_business_set; drop the column.

alter table workspace.profiles
  add column maps_url text check (maps_url is null or (
    char_length(maps_url) <= 500
    and maps_url ~ '^https://(maps\.app\.goo\.gl|maps\.google\.com|(goo\.gl|(www\.)?google\.com)/maps|g\.co/kgs)([/?#][A-Za-z0-9._~:/?#@!$&''()*+,;=%\u00a0-\ufffd-]*)?$'
    and maps_url !~* '(^https://[^/?#]+/(u|%75)(r|%72)(l|%6c)([/?#]|$)|(/|%2f)(\.|%2e){1,2}(/|%2f|[?#]|$)|%25|%(0[0-9a-f]|1[0-9a-f]|7f)|%c2%([89][0-9a-f]|ad)|%e2%80%(8[b-f]|a[89a-e])|%e2%81%a[0-46-9]|%ef%bb%bf|%f3%a0%8[01]%)'
    and app.text_is_clean(maps_url)));
comment on column workspace.profiles.maps_url is 'SAFE: the shop''s own public Google Maps link (https, Google hosts only, pattern CHECK); shared by the assistant as fixed words';

-- the read: the key only when there is a value
do $patch$
declare
  v_def text := pg_get_functiondef('app.workspace_business_json(uuid)'::regprocedure);
  v_old text := $q$'updated_at', p.updated_at)$q$;
  v_new text := $q$'updated_at', p.updated_at) || jsonb_strip_nulls(jsonb_build_object('maps_url', p.maps_url))$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'workspace_business_json has changed: the maps link patch no longer fits';
  end if;
  if position('maps_url' in v_def) > 0 then
    raise exception 'workspace_business_json already reads maps_url: look before patching';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;

-- the save: one more key (the Owner check at the top of the function is unchanged)
do $patch$
declare
  v_def  text := pg_get_functiondef('public.workspace_business_set(uuid, jsonb)'::regprocedure);
  v_old1 text := $q$k not in ('name', 'type', 'type_label', 'city', 'phone', 'address_line', 'area', 'pincode', 'languages')$q$;
  v_new1 text := $q$k not in ('name', 'type', 'type_label', 'city', 'phone', 'address_line', 'area', 'pincode', 'languages', 'maps_url')$q$;
  v_old2 text := $q$  if p_patch ? 'languages' then$q$;
  v_new2 text := $q$  -- the shop's Google Maps link (22 Dec 2026): null clears it; the column's CHECK is the rule (https, Google Maps hosts only, at most 500 characters)
  if p_patch ? 'maps_url' then
    if jsonb_typeof(p_patch -> 'maps_url') not in ('string', 'null') then
      perform app.workspace_error('invalid');
    end if;
    begin
      update workspace.profiles set maps_url = btrim(p_patch ->> 'maps_url') where tenant_id = p_tenant_id;
    exception when check_violation then
      perform app.workspace_error('invalid');
    end;
    v_changed := array_append(v_changed, 'maps_url');
  end if;
  if p_patch ? 'languages' then$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1 then
    raise exception 'workspace_business_set has changed: the maps link patch no longer fits';
  end if;
  if position('maps_url' in v_def) > 0 then
    raise exception 'workspace_business_set already saves maps_url: look before patching';
  end if;
  execute replace(replace(v_def, v_old1, v_new1), v_old2, v_new2);
end;
$patch$;

-- what the fixed "where is the shop" reply needs, for ONE workspace: the scheduler account only (the worker's automatic WhatsApp reply; the phone call's fact pack)
create function public.scheduler_shop_place(p_tenant_id uuid) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
declare
  v_out   jsonb;
  v_hours jsonb;
begin
  if auth.uid() is null or not app.is_scheduler() or p_tenant_id is null then
    perform app.scheduler_error('deny');
  end if;
  -- the hours: the shop's own saved hours win (store_settings.weekly_hours, as the phone pack since 20261231998650), else the assistant's days and hours
  select jsonb_build_object('days', to_jsonb(s.call_days), 'from_minute', s.call_from_minute, 'to_minute', s.call_to_minute)
    into v_hours from public.assistant_settings s where s.tenant_id = p_tenant_id;
  if exists (select 1 from public.store_settings st where st.tenant_id = p_tenant_id) then
    select coalesce(v_hours, '{}'::jsonb) || jsonb_build_object('weekly', st.weekly_hours, 'closed_dates', to_jsonb(st.closed_dates)) into v_hours from public.store_settings st where st.tenant_id = p_tenant_id;
  end if;
  select jsonb_build_object('name', t.name, 'town', p.town, 'address_line', p.address_line, 'area', p.area, 'pincode', p.pincode, 'maps_url', p.maps_url, 'hours', v_hours)
    into v_out
    from public.tenants t left join workspace.profiles p on p.tenant_id = t.id
   where t.id = p_tenant_id and t.archived_at is null;
  return coalesce(v_out, '{}'::jsonb);
end;
$$;
revoke all on function public.scheduler_shop_place(uuid) from public, anon;
grant execute on function public.scheduler_shop_place(uuid) to authenticated;
comment on function public.scheduler_shop_place(uuid) is 'The scheduler account only: the shop''s name, town, street address, saved Google Maps link and the shop''s hours (its own saved hours, else the assistant''s), for the fixed location reply. Read-only.';

-- the CALL's pack: the shop's address and name (never the link), only when an address line or a town is saved
do $patch$
declare
  v_def text := pg_get_functiondef('public.phone_fact_pack(uuid)'::regprocedure);
  v_old text := $q$return jsonb_build_object('notes', v_notes,$q$;
  v_new text := $q$return coalesce((select jsonb_build_object('place', jsonb_strip_nulls(jsonb_build_object('name', left(btrim(t.name), 120), 'address_line', left(btrim(p.address_line), 160), 'area', left(btrim(p.area), 80), 'town', left(btrim(p.town), 80))))
                     from workspace.profiles p join public.tenants t on t.id = p.tenant_id
                    where p.tenant_id = p_tenant_id and (p.address_line is not null or p.town is not null)), '{}'::jsonb)
         || jsonb_build_object('notes', v_notes,$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'phone_fact_pack has changed: the shop address patch no longer fits';
  end if;
  if position('''place''' in v_def) > 0 or position('maps_url' in v_def) > 0 then
    raise exception 'phone_fact_pack already carries a place: look before patching';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;

-- THE FIXED LOCATION REPLY AND THE CONTENT FLAGS (review of #1693): the owner's own saved address ("Near Example Bank", "Court Road") and link must not make THIS reply wait for approval every time,
-- while every other message, and every other word of this one, is flagged exactly as before.
--   * app.outbox_flag_text(tenant, body): the text the content flags read. Unchanged, EXCEPT inside public.scheduler_location_reply_submit (a transaction-local setting it alone sets, for one workspace):
--     there the workspace's own saved maps_url, address line, area, town and PIN code (read here from workspace.profiles, never passed in by the caller) are taken out before the flags are computed.
--   * app.outbox_decide_content: its first line computes the flags on app.outbox_flag_text(p_tenant, p_body) (a PATCH of the live definition, anchor: the declaration line of v_flags; the complaint
--     check of the customer's own message is untouched).
--   * public.scheduler_location_reply_submit(enquiry, text, language, gloss): the scheduler account only; the text must hold the workspace's saved link; then exactly public.scheduler_auto_reply_submit
--     (consent, STOP, the window, limits, the switches, once only) with the setting on, and the setting off again.
create function app.outbox_flag_text(p_tenant uuid, p_body text) returns text
language plpgsql
stable
set search_path = ''
as $$
declare
  v text := p_body;
  x text;
begin
  if p_body is null or p_tenant is null or coalesce(current_setting('app.location_reply_tenant', true), '') <> p_tenant::text then
    return p_body;
  end if;
  for x in
    select btrim(v_part) from workspace.profiles p, unnest(array[p.maps_url, p.address_line, p.area, p.town, p.pincode]) v_part
     where p.tenant_id = p_tenant and v_part is not null and char_length(btrim(v_part)) >= 2
     order by char_length(btrim(v_part)) desc
  loop
    v := replace(v, x, ' ');
  end loop;
  return v;
end;
$$;
revoke all on function app.outbox_flag_text(uuid, text) from public, anon, authenticated, service_role;

do $patch$
declare
  v_def text := pg_get_functiondef('app.outbox_decide_content(uuid, uuid, text, text, boolean, boolean, timestamptz)'::regprocedure);
  v_old text := $q$v_flags   text[] := app.outbox_content_flags(p_body);$q$;
  v_new text := $q$v_flags   text[] := app.outbox_content_flags(app.outbox_flag_text(p_tenant, p_body));$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'outbox_decide_content has changed: the location reply patch no longer fits';
  end if;
  if position('outbox_flag_text' in v_def) > 0 then
    raise exception 'outbox_decide_content already reads outbox_flag_text: look before patching';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;

create function public.scheduler_location_reply_submit(p_enquiry_id uuid, p_text text, p_language text, p_gloss_en text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_tenant uuid;
  v_url    text;
  v_out    jsonb;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_enquiry_id is null or p_text is null then
    perform app.scheduler_error('invalid');
  end if;
  select e.tenant_id into v_tenant from public.enquiries e where e.id = p_enquiry_id and e.channel = 'whatsapp';
  if not found then
    return jsonb_build_object('outcome', 'not_pending');
  end if;
  select p.maps_url into v_url from workspace.profiles p where p.tenant_id = v_tenant;
  if v_url is null or position(v_url in p_text) = 0 then
    perform app.scheduler_error('invalid');   -- only the fixed location reply (it holds the saved link) is submitted here
  end if;
  perform set_config('app.location_reply_tenant', v_tenant::text, true);
  v_out := public.scheduler_auto_reply_submit(p_enquiry_id, p_text, p_language, p_gloss_en, false);
  perform set_config('app.location_reply_tenant', '', true);
  return v_out;
end;
$$;
revoke all on function public.scheduler_location_reply_submit(uuid, text, text, text) from public, anon;
grant execute on function public.scheduler_location_reply_submit(uuid, text, text, text) to authenticated;
comment on function public.scheduler_location_reply_submit(uuid, text, text, text) is 'The scheduler account only: the fixed WhatsApp location reply, submitted as an automatic reply whose content flags ignore the workspace''s own saved address and link.';
