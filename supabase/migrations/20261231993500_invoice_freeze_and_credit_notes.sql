-- The invoice series (30 Nov 2026 audit). (1) An ISSUED invoice or credit note cannot be changed or removed by anything, and a number counter never goes back: until now only habit kept this. (2) A credit note can be raised against
-- ANY invoice by Stack19's owner or finance staff (until now only our own top-up refund made one: a subscription refund, or a refund made at the payment provider, left the invoice standing). It moves no money and no credits.
-- (3) A refund the payment provider reports that has no credit note shows as a staff alert until one is raised.

-- ------------------------------------------------------------------------------------------------------------------------------ (1) frozen
create function pricing.invoice_frozen() returns trigger language plpgsql set search_path = '' as
$$
begin
  if tg_op = 'UPDATE' then
    -- only the bookkeeping of the receipt e-mail moves after issue
    if (to_jsonb(new) - 'receipt_sent_at' - 'receipt_sends') is distinct from (to_jsonb(old) - 'receipt_sent_at' - 'receipt_sends') then
      raise exception 'an issued invoice cannot be changed: raise a credit note' using errcode = 'restrict_violation';
    end if;
    return new;
  end if;
  raise exception 'an issued invoice cannot be removed: raise a credit note' using errcode = 'restrict_violation';
end $$;
revoke all on function pricing.invoice_frozen() from public, anon, authenticated, service_role;
create trigger invoices_frozen before update or delete on pricing.invoices for each row execute function pricing.invoice_frozen();
create trigger invoices_not_emptied before truncate on pricing.invoices for each statement execute function pricing.invoice_frozen();

create function pricing.invoice_counter_forward() returns trigger language plpgsql set search_path = '' as
$$
begin
  if tg_op = 'UPDATE' and new.series = old.series and new.fy = old.fy and new.last_no >= old.last_no then
    return new;
  end if;
  raise exception 'an invoice number counter only goes forward' using errcode = 'restrict_violation';
end $$;
revoke all on function pricing.invoice_counter_forward() from public, anon, authenticated, service_role;
create trigger invoice_counters_forward before update or delete on pricing.invoice_counters for each row execute function pricing.invoice_counter_forward();
create trigger invoice_counters_not_emptied before truncate on pricing.invoice_counters for each statement execute function pricing.invoice_counter_forward();

-- ------------------------------------------------------------------------------------------------------------------------------ (2) a credit note by staff
do $do$
declare v_def text;
begin
  select pg_get_constraintdef(c.oid) into strict v_def from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%resend_invoice%';
  execute format('alter table admin.audit drop constraint %I', (select c.conname from pg_constraint c where c.conrelid = 'admin.audit'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%resend_invoice%'));
  execute 'alter table admin.audit add constraint audit_action_check ' || replace(v_def, '''resend_invoice''::text', '''resend_invoice''::text, ''credit_note''::text');
end $do$;

create function public.admin_invoice_credit_note(p_tenant_id uuid, p_number text, p_total_paise bigint, p_reason_code text, p_reason_text text, p_key text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare
  v_staff admin.staff;
  v_text  text := btrim(coalesce(p_reason_text, ''));
  i       pricing.invoices;
  c       pricing.invoices;
  v_done_total bigint;
  v_done_gst   bigint;
  v_gst   bigint;
  v_note  jsonb;
begin
  v_staff := admin.staff_check(array['owner', 'finance']);
  if p_tenant_id is null or p_number is null or p_number !~ '^S19-[0-9]{4}-[0-9]{6}$' or p_total_paise is null or p_total_paise <= 0 or p_key is null or p_key !~ '^[A-Za-z0-9_-]{8,64}$'
     or p_reason_code is null or p_reason_code not in ('support_ticket', 'customer_asked', 'privacy_request', 'incident', 'billing_dispute', 'other') then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  if char_length(v_text) not between 3 and 300 or not app.text_is_clean(v_text) then
    raise exception 'a reason is required' using errcode = 'SM946';
  end if;
  perform admin.second_confirm();
  -- one note at a time per invoice (the lock changes nothing)
  select * into i from pricing.invoices x where x.tenant_id = p_tenant_id and x.number = p_number for update;
  if not found then
    raise exception 'not found' using errcode = '23503';
  end if;
  select * into c from pricing.invoices x where x.tenant_id = p_tenant_id and x.kind = 'credit_note' and x.ref = 'cn_' || p_key;
  if found then   -- the same request again: the same note, never a second one
    if c.against_number is distinct from i.number or c.total_paise <> p_total_paise then
      raise exception 'invalid input' using errcode = '22023';
    end if;
    return jsonb_build_object('number', c.number, 'total_paise', c.total_paise, 'gst_paise', c.gst_paise, 'against_number', i.number, 'replayed', true);
  end if;
  if exists (select 1 from pricing.refunds r join pricing.orders o on o.tenant_id = r.tenant_id and o.order_id = r.order_id where r.tenant_id = p_tenant_id and r.status = 'pending' and r.payment_ref = i.ref) then
    raise exception 'a refund of this payment is in progress' using errcode = 'SM937';
  end if;
  select coalesce(sum(x.total_paise), 0), coalesce(sum(x.gst_paise), 0) into v_done_total, v_done_gst from pricing.invoices x where x.tenant_id = p_tenant_id and x.kind = 'credit_note' and x.against_number = i.number;
  if v_done_total + p_total_paise > i.total_paise then
    raise exception 'more than is left on this invoice' using errcode = 'SM963';
  end if;
  -- the tax is the invoice's own share; the last note takes exactly what is left, so the notes never differ from the invoice by a paisa
  v_gst := case when v_done_total + p_total_paise = i.total_paise then i.gst_paise - v_done_gst
                else least(round(p_total_paise::numeric * i.gst_paise / i.total_paise)::bigint, i.gst_paise - v_done_gst) end;
  v_note := pricing.invoice(p_tenant_id, 'credit_note', 'cn_' || p_key, p_total_paise - v_gst, v_gst, i.number);
  perform admin.log(v_staff.user_id, 'credit_note', p_tenant_id, null, p_reason_code, v_text, 'invoice', v_note ->> 'number', true);
  return jsonb_build_object('number', v_note ->> 'number', 'total_paise', p_total_paise, 'gst_paise', v_gst, 'against_number', i.number, 'replayed', false);
end $$;
revoke all on function public.admin_invoice_credit_note(uuid, text, bigint, text, text, text) from public, anon;
grant execute on function public.admin_invoice_credit_note(uuid, text, bigint, text, text, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ (3) a refund reported by the payment provider
do $do$
declare v_name text;
begin
  select c.conname into strict v_name from pg_constraint c where c.conrelid = 'pricing.events'::regclass and c.contype = 'c' and pg_get_constraintdef(c.oid) like '%charge_succeeded%';
  execute format('alter table pricing.events drop constraint %I', v_name);
  alter table pricing.events add constraint events_kind_check check (kind in ('charge_succeeded', 'charge_failed', 'halted', 'cancelled', 'payg_fee', 'refund_seen'));
end $do$;

create function public.scheduler_billing_refund_seen(p_order_id text, p_refund_id text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_tenant uuid;
begin
  if auth.uid() is null or not app.is_billing_webhook() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_order_id is null or p_order_id !~ '^[A-Za-z0-9_.:-]{3,100}$' or p_refund_id is null or p_refund_id !~ '^[A-Za-z0-9_-]{1,60}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  select o.tenant_id into v_tenant from pricing.orders o where o.order_id = p_order_id;
  if v_tenant is null then
    return jsonb_build_object('recorded', false);
  end if;
  insert into pricing.events (tenant_id, event_id, kind) values (v_tenant, 'rf:' || p_refund_id, 'refund_seen') on conflict (tenant_id, event_id) do nothing;
  return jsonb_build_object('recorded', true);
end $$;
revoke all on function public.scheduler_billing_refund_seen(text, text) from public, anon;
grant execute on function public.scheduler_billing_refund_seen(text, text) to authenticated;

create function admin.refund_note_alerts(p_role text) returns jsonb language sql stable security definer set search_path = '' as
$$
  select coalesce(jsonb_agg(x.item), '[]'::jsonb) from (
    select jsonb_build_object('id', md5('refund_without_credit_note:' || e.tenant_id || ':' || e.event_id)::uuid, 'kind', 'refund_without_credit_note', 'severity', 'warn',
             'title', 'A refund has no credit note', 'created_at', e.at, 'acknowledged', false,
             'detail', 'The payment provider reports refund ' || substr(e.event_id, 4) || ' for ' || t.name || '. Raise a credit note against that invoice with the key cf' || substr(e.event_id, 4) || '.') as item
      from pricing.events e join public.tenants t on t.id = e.tenant_id
     where p_role in ('owner', 'finance') and e.kind = 'refund_seen'
       and not exists (select 1 from pricing.refunds r where r.tenant_id = e.tenant_id and r.provider_ref = substr(e.event_id, 4))
       and not exists (select 1 from pricing.invoices i where i.tenant_id = e.tenant_id and i.kind = 'credit_note' and i.ref = 'cn_cf' || substr(e.event_id, 4))
     order by e.at desc limit 50
  ) x
$$;
revoke all on function admin.refund_note_alerts(text) from public, anon, authenticated, service_role;

do $do$
declare
  v_marker constant text := 'admin.webhook_alerts(v_staff.role)';
  v_def text;
begin
  select pg_get_functiondef(p.oid) into strict v_def from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname = 'admin_alerts_list';
  if position(v_marker in v_def) = 0 then
    raise exception 'the alert list does not read as expected';
  end if;
  execute replace(v_def, v_marker, v_marker || ' || admin.refund_note_alerts(v_staff.role)');
end $do$;
