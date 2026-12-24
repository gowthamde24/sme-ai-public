-- What was approved is what goes (23 Dec 2026, review of #1755).
--
-- Before: a message made from a template (picked in a chat, or the hello of a waiting message) kept only its words. At sending time app.wa_send_context rendered every approved template again and took the one
-- whose words were the same. Between the approval (say 23:00) and the sending (the morning) the customer's need, their name or the business name can change, or the template can be paused; then nothing matched
-- and the PURPOSE FALLBACK took the oldest approved template of that purpose, also a marketing one, for a customer who never agreed to marketing.
--
-- Now:
--   * public.outbox_messages.wa_template_id        the template a message was made from; wa_template_lengths = the length of each of its values {{1}}, {{2}}, {{3}} in the message's words. The values themselves are
--                                                  NOT kept a second time (they are personal data and erased with the words): app.wa_template_values reads them back out of the words, or answers null.
--   * app.conversation_template_send(_in)          writes both when the message is made.
--   * app.wa_send_context                          such a message goes with exactly that template and exactly those values, or not at all: no template (the sender then marks it failed, `template_required`) when the
--                                                  template is no longer approved, its words were changed, the message was edited, or it is marketing and the customer has not agreed to marketing now.
--                                                  Inside an open 24-hour window the words themselves go, as before (also when a person edited them), but not those of a template that may not go now.
--                                                  The purpose fallback stays for automatic messages that never had a template of their own (a visit's reminder, a trip update), and leaves marketing
--                                                  templates out unless the customer has agreed to marketing at that moment.
--                                                  WORDS A PERSON WROTE OR APPROVED (a typed message, a payment link, a visit offer; what a job or the assistant sends; the WhatsApp step of an approved list) are never
--                                                  swapped for another template's: only a template that CARRIES them (one variable, which takes the message's own text) may be used, else the message fails.
--                                                  Marketing consent is asked at the moment of sending on EVERY path (campaigns and rules too): without it neither the template nor its words go.
--                                                  A rule's named template and a campaign's are found as before.
--   * messages waiting now, made the old way       (the person's own, not a reply): the template whose words they are is written on them; where there is none, the empty id: they fail, they never fall back.
-- Works before and after 20261231998802 (#1755), in either order.
--
-- WAY BACK (a new migration): the bodies of app.wa_send_context and of the send function as they are without the lines marked 998804; the two columns may stay.

alter table public.outbox_messages add column wa_template_id uuid, add column wa_template_lengths integer[];
comment on column public.outbox_messages.wa_template_id is 'SAFE: an id: the WhatsApp template this message was made from (the empty id = it was, and the template is not known). Null = it never had one';
comment on column public.outbox_messages.wa_template_lengths is 'SAFE: numbers: how long each filled value is in the words';

-- the values of a template, read out of the words it was filled into; null when these words are not this template with values of these lengths
create function app.wa_template_values(p_template text, p_words text, p_lengths integer[]) returns text[]
language plpgsql
immutable
set search_path = ''
as $$
declare
  t   text := btrim(p_template);
  w   text := p_words;
  v   text[] := '{}';
  n   integer;
  pos integer;
  one text;
begin
  if t is null or w is null or p_lengths is null then
    return null;
  end if;
  loop
    pos := (regexp_instr(t, '\{\{[1-9]\}\}'));
    if pos = 0 then
      return case when t = w then v end;
    end if;
    if left(w, pos - 1) <> left(t, pos - 1) then
      return null;
    end if;
    n := substr(t, pos + 2, 1)::integer;
    if p_lengths[n] is null then
      return null;
    end if;
    one := substr(w, pos, p_lengths[n]);
    if char_length(one) <> p_lengths[n] or (v[n] is not null and v[n] <> one) then
      return null;
    end if;
    v[n] := one;
    t := substr(t, pos + 5);
    w := substr(w, pos + p_lengths[n]);
  end loop;
end;
$$;
revoke all on function app.wa_template_values(text, text, integer[]) from public, anon, authenticated, service_role;

-- how long the values of a template are for this customer now (the same values app.wa_template_render fills in)
create function app.wa_template_value_lengths(t integrations.wa_templates, p_tenant uuid, p_contact uuid, p_third text) returns integer[]
language sql
stable
security definer
set search_path = ''
as $$
  select array[char_length(app.wa_first_name(p_contact, t.language)), char_length(coalesce((select tn.name from public.tenants tn where tn.id = p_tenant), '')), char_length(coalesce(p_third, ''))]
$$;
revoke all on function app.wa_template_value_lengths(integrations.wa_templates, uuid, uuid, text) from public, anon, authenticated, service_role;

create function pg_temp.swap_998804(p_def text, p_old text, p_new text) returns text language plpgsql as $$
begin
  if (length(p_def) - length(replace(p_def, p_old, ''))) / length(p_old) <> 1 then
    raise exception 'send the approved template: a function is not what this migration expects (anchor %)', left(p_old, 80);
  end if;
  return replace(p_def, p_old, p_new);
end $$;

-- 1. a message made from a template remembers it
do $patch$
declare
  v    text;
  v_at integer;
  v_to integer;
begin
  v := pg_get_functiondef(coalesce(to_regprocedure('app.conversation_template_send_in(uuid,uuid,uuid,uuid,text)'), to_regprocedure('public.conversation_template_send(uuid,uuid,uuid,uuid)')));
  v := pg_temp.swap_998804(v, $q$  t         integrations.wa_templates;
begin$q$, $q$  t         integrations.wa_templates;
  v_made    jsonb;   -- 998804
begin$q$);
  v := pg_temp.swap_998804(v, $q$  return app.outbox_submit_core($q$, $q$  v_made := app.outbox_submit_core($q$);
  v := pg_temp.swap_998804(v, $q$    'owner');
end;$q$, $q$    'owner');
  -- 998804: exactly this template with exactly these values goes, or nothing (a blocked message goes nowhere, a repeated press changes nothing)
  update public.outbox_messages m
     set wa_template_id = t.id, wa_template_lengths = app.wa_template_value_lengths(t, p_tenant_id, v_contact, app.wa_third_for(t, p_tenant_id, p_lead_id, null))
   where m.id = p_message_id and m.tenant_id = p_tenant_id and m.wa_template_id is null and m.status in ('queued', 'needs_approval') and (v_made ->> 'replayed')::boolean is not true;
  if exists (select 1 from public.outbox_messages m where m.id = p_message_id and m.wa_template_id = t.id and (v_made ->> 'replayed')::boolean is not true
                and app.wa_template_values(t.body, m.body, m.wa_template_lengths) is null) then
    perform app.outbox_error('invalid');   -- its words are not the template with its values: it could never go
  end if;
  return v_made;
end;$q$);
  execute v;

  -- 2. the sender
  v := pg_get_functiondef('app.wa_send_context(public.outbox_messages,timestamp with time zone)'::regprocedure);
  v := pg_temp.swap_998804(v, $q$  v_purpose text;
$q$, $q$  v_purpose text;
  v_values  text[];                                                        -- 998804
  v_marketing_ok boolean := exists (select 1 from public.contacts c where c.tenant_id = m.tenant_id and c.id = m.contact_id and c.marketing_consent = 'granted');
  -- 998804: words a person wrote or approved: another template's words never go in their place (a template with one variable carries them)
  v_own_words boolean := coalesce(m.source, 'system') in ('owner', 'assistant')
                         or exists (select 1 from public.outreach_attempts oa where oa.tenant_id = m.tenant_id and oa.message_id = m.id and oa.template is null);
$q$);
  v_at := position($q$  if m.source = 'owner' and m.category <> 'reply_to_inbound' then$q$ in v);
  v_to := position($q$  if t.id is not null then
    null;
  elsif m.category = 'campaign_reminder' then$q$ in v);
  if v_at = 0 or v_to < v_at then
    raise exception 'send the approved template: wa_send_context is not what this migration expects (the picked template)';
  end if;
  v := left(v, v_at - 1) || $q$  if m.wa_template_id is not null then
    -- 998804: the message was made from this template: this one with these values, or none (approved now, the same words, marketing only with marketing consent now)
    select w.* into t from integrations.wa_templates w
     where w.id = m.wa_template_id and w.tenant_id = m.tenant_id and w.status = 'approved' and w.language = m.language and (w.category <> 'marketing' or v_marketing_ok);
    v_open := v_open and (t.id is not null or m.wa_template_id = '00000000-0000-0000-0000-000000000000');   -- a paused template: its words do not go as plain text either
    v_values := app.wa_template_values(t.body, m.body, m.wa_template_lengths);
    if v_values is null then
      t := null;
    end if;
  elsif m.category = 'campaign_reminder' then$q$ || substr(v, v_to + length($q$  if t.id is not null then
    null;
  elsif m.category = 'campaign_reminder' then$q$));
  v := pg_temp.swap_998804(v, $q$x.purpose = v_purpose and x.language = m.language and x.status = 'approved'$q$,
                              $q$x.purpose = v_purpose and x.language = m.language and x.status = 'approved' and (x.category <> 'marketing' or v_marketing_ok) and (not v_own_words or (x.body like '%{{1}}%' and x.body not like '%{{2}}%' and x.body not like '%{{3}}%'))$q$);
  v := pg_temp.swap_998804(v, $q$x.purpose = 'lead' and x.language = m.language and x.status = 'approved'$q$,
                              $q$x.purpose = 'lead' and x.language = m.language and x.status = 'approved' and (x.category <> 'marketing' or v_marketing_ok) and (not v_own_words or (x.body like '%{{1}}%' and x.body not like '%{{2}}%' and x.body not like '%{{3}}%'))$q$);
  v := pg_temp.swap_998804(v, $q$  if t.id is not null and t.body like '%{{3}}%' and app.wa_third_value(t, m) is null then$q$, $q$  if t.category = 'marketing' and not v_marketing_ok then
    t := null;   -- 998804: agreed to marketing when it was planned, not any more ("Stop promotions" in between): nothing goes, its words neither
    v_open := false;
  end if;
  if v_values is null and t.id is not null and t.body like '%{{3}}%' and app.wa_third_value(t, m) is null then$q$);
  v := pg_temp.swap_998804(v, $q$ || case when t.body like '%{{2}}%'$q$, $q$ || case when cardinality(v_values) > 0 then jsonb_build_object('variables', to_jsonb(v_values)) when t.body like '%{{2}}%'$q$);
  execute v;
end;
$patch$;
drop function pg_temp.swap_998804(text, text, text);

-- 3. what waits now, made the old way: its template by its words, as the sender looked for it until today; else the empty id
update public.outbox_messages m
   set wa_template_id = coalesce(f.id, '00000000-0000-0000-0000-000000000000'), wa_template_lengths = f.lengths
  from (select o.id as message_id, w.id, w.lengths
          from public.outbox_messages o
          left join lateral (select x.id, app.wa_template_value_lengths(x, o.tenant_id, o.contact_id, app.wa_third_for(x, o.tenant_id, o.lead_id, o.id)) as lengths
                               from integrations.wa_templates x
                              where x.tenant_id = o.tenant_id and x.status = 'approved' and x.language = o.language and x.purpose in ('visit', 'followup', 'order_status', 'info', 'lead')
                                and btrim(app.wa_template_render(x, o.tenant_id, o.contact_id, app.wa_third_for(x, o.tenant_id, o.lead_id, o.id))) = o.body
                              order by x.created_at, x.id limit 1) w on true
         where o.status in ('queued', 'needs_approval') and o.source = 'owner' and o.category <> 'reply_to_inbound') f
 where m.id = f.message_id;
