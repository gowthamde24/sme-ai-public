-- Registry for the generic cross-tenant test (11_generic_tenant_tables.test.sql) and the guards in
-- 06_catalog_guards.test.sql. EVERY tenant-owned table (any public table with a tenant_id column)
-- must be registered here: an unregistered table is a failing guard. Future tickets append rows.
--
-- insert_sql / update_set / delete_sql are templates rendered with format():
--   %1$L tenant id   %2$L new row id   %3$L that tenant's base company   %4$L its base contact
--   %5$L a fresh unaffiliated user (for memberships)
-- insert_sql is both the privileged fixture builder and the "client insert" attempt.
-- update_set is a harmless self-assignment (exercises privilege + RLS without changing data).
create schema if not exists tests;

drop table if exists tests.role_matrix;
drop table if exists tests.tenant_table_registry;

create table tests.tenant_table_registry (
  table_name text primary key,
  insert_sql text not null,
  update_set text not null,
  delete_sql text not null,
  keyset_index_required boolean not null default true
);

create table tests.role_matrix (
  table_name  text not null references tests.tenant_table_registry (table_name),
  role        text not null check (role in ('owner', 'admin', 'sales', 'viewer')),
  can_select  boolean not null,
  can_insert  boolean not null,
  can_update  boolean not null,
  can_delete  boolean not null,
  primary key (table_name, role)
);

insert into tests.tenant_table_registry (table_name, insert_sql, update_set, delete_sql, keyset_index_required) values
  ('companies',
   $$insert into public.companies (id, tenant_id, name) values (%2$L, %1$L, 'Generic Co')$$,
   'name = name', $$delete from public.companies where id = %2$L$$, true),
  -- job DP part 5: the Owner's own voice (written only by the Owner's functions; no module guard: every business type may have one)
  ('own_voices',
   $$insert into public.own_voices (id, tenant_id, status, consenting_name, consent_sentence, consented_by, consented_at, bucket, sample_path, consent_path) values (%2$L, %1$L, 'pending', 'Generic Person', 'I, Generic Person, allow Stack19 to create an AI voice of me for Generic Co', %5$L, now(), 'ovc-' || %1$L, %2$L || '/sample.wav', %2$L || '/consent.wav') on conflict do nothing$$,
   'status = status', $$delete from public.own_voices where id = %2$L$$, true),
  ('contacts',
   $$insert into public.contacts (id, tenant_id, company_id, full_name) values (%2$L, %1$L, %3$L, 'Generic Contact')$$,
   'full_name = full_name', $$delete from public.contacts where id = %2$L$$, true),
  ('products',
   $$insert into public.products (id, tenant_id, sku, name) values (%2$L, %1$L, 'G-' || left(%2$L, 8), 'Generic Product')$$,
   'name = name', $$delete from public.products where id = %2$L$$, true),
  ('leads',
   $$insert into public.leads (id, tenant_id, company_id, contact_id) values (%2$L, %1$L, %3$L, %4$L)$$,
   'status = status', $$delete from public.leads where id = %2$L$$, true),
  ('opportunities',
   $$insert into public.opportunities (id, tenant_id, company_id, contact_id, title) values (%2$L, %1$L, %3$L, %4$L, 'Generic Opp')$$,
   'title = title', $$delete from public.opportunities where id = %2$L$$, true),
  ('consent_events',
   $$insert into public.consent_events (id, tenant_id, contact_id, event_type, channel) values (%2$L, %1$L, %4$L, 'withdrawn', 'email')$$,
   'channel = channel', $$delete from public.consent_events where id = %2$L$$, true),
  -- T004. evidence_links builds its own evidence row in the same statement (a CTE) so that every
  -- generated insert is a new (company, evidence) pair; the link and the evidence share the id.
  ('evidence',
   $$insert into public.evidence (id, tenant_id, kind, provider, url, snippet) values (%2$L, %1$L, 'web_page', 'manual', 'https://example.test/generic', 'Generic snippet')$$,
   'archived_at = archived_at', $$delete from public.evidence where id = %2$L$$, true),
  ('evidence_links',
   $$with e as (insert into public.evidence (id, tenant_id, kind, provider, url) values (%2$L, %1$L, 'web_page', 'manual', 'https://example.test/generic-link') returning id)
     insert into public.evidence_links (id, tenant_id, evidence_id, company_id) select %2$L, %1$L, e.id, %3$L from e$$,
   'archived_at = archived_at', $$delete from public.evidence_links where id = %2$L$$, true),
  ('claims',
   $$insert into public.claims (id, tenant_id, company_id, predicate, value, confidence) values (%2$L, %1$L, %3$L, 'exports_to', 'Generic value', 'low')$$,
   'archived_at = archived_at', $$delete from public.claims where id = %2$L$$, true),
  -- T005. None of these tables is updated or deleted by anyone. import_batches / import_rows are written
  -- only by public.import_lead_rows, so no role may insert into them directly.
  ('icp_config_versions',
   $$insert into public.icp_config_versions (id, tenant_id, engine, schema_version, config) values (%2$L, %1$L, 'icp-rules', 1, '{"factors":[{"id":"fit","max_points":100}],"bands":[]}'::jsonb)$$,
   'engine = engine', $$delete from public.icp_config_versions where id = %2$L$$, true),
  ('lead_labels',
   $$insert into public.lead_labels (id, tenant_id, lead_id, label) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'maybe')$$,
   'label = label', $$delete from public.lead_labels where id = %2$L$$, true),
  ('data_exports',
   $$insert into public.data_exports (id, tenant_id, kind, format, row_count, content_sha256) values (%2$L, %1$L, 'lead_labels', 'csv', 0, repeat('0', 64))$$,
   'format = format', $$delete from public.data_exports where id = %2$L$$, true),
  ('import_batches',
   $$insert into public.import_batches (id, tenant_id, content_sha256, row_count, rejected_count) values (%2$L, %1$L, repeat('1', 64), 1, 1)$$,
   'row_count = row_count', $$delete from public.import_batches where id = %2$L$$, true),
  ('import_rows',
   $$with b as (insert into public.import_batches (id, tenant_id, content_sha256, row_count, rejected_count) values (%2$L, %1$L, repeat('2', 64), 1, 1) returning id)
     insert into public.import_rows (id, tenant_id, batch_id, row_no, outcome, reason) select %2$L, %1$L, b.id, 1, 'rejected', 'invalid_row' from b$$,
   'row_no = row_no', $$delete from public.import_rows where id = %2$L$$, true),
  -- T006 (ADR 0013). Written only by SECURITY DEFINER functions: no role inserts, updates or deletes directly.
  -- tenant_agent_settings has one row per tenant, so its fixture builder is an upsert.
  ('tenant_agent_settings',
   $$insert into public.tenant_agent_settings (tenant_id, enabled) values (%1$L, true) on conflict (tenant_id) do update set enabled = true$$,
   'enabled = enabled', $$delete from public.tenant_agent_settings where tenant_id = %1$L$$, false),
  ('agent_runs',
   $$insert into public.agent_runs (id, tenant_id, started_by, agent_name, agent_version, company_id, expires_at, input_sha256, input_refs)
     values (%2$L, %1$L, %5$L, 'selftest', 'v1', %3$L, now() + interval '15 minutes', repeat('0', 64), '{}'::jsonb)$$,
   'status = status', $$delete from public.agent_runs where id = %2$L$$, true),
  ('agent_run_steps',
   $$with r as (insert into public.agent_runs (id, tenant_id, started_by, agent_name, agent_version, company_id, expires_at, input_sha256, input_refs)
                values (%2$L, %1$L, %5$L, 'selftest', 'v1', %3$L, now() + interval '15 minutes', repeat('0', 64), '{}'::jsonb) returning id)
     insert into public.agent_run_steps (id, tenant_id, run_id, started_by, step_key, kind, status)
     select %2$L, %1$L, r.id, %5$L, 'step-' || left(%2$L, 8), 'tool_call', 'ok' from r$$,
   'status = status', $$delete from public.agent_run_steps where id = %2$L$$, true),
  -- T007 M2 / 3: the daily cost ledger. Owner / Admin read it, nobody writes it directly; never paginated.
  ('agent_cost_reservations',
   $$with r as (insert into public.agent_runs (id, tenant_id, started_by, agent_name, agent_version, company_id, expires_at, input_sha256, input_refs)
                values (%2$L, %1$L, %5$L, 'selftest', 'v1', %3$L, now() + interval '15 minutes', repeat('0', 64), '{}'::jsonb) returning id)
     insert into public.agent_cost_reservations (id, tenant_id, run_id, step_key, cost_day, max_input_tokens, max_output_tokens, reserved_micros, args_sha256)
     select %2$L, %1$L, r.id, 'usage-' || left(%2$L, 8), current_date, 1, 1, 1, repeat('0', 64) from r$$,
   'reserved_micros = reserved_micros', $$delete from public.agent_cost_reservations where id = %2$L$$, false),
  ('erasure_requests',
   $$insert into public.erasure_requests (id, tenant_id, scope, requested_by, execute_after) values (%2$L, %1$L, 'tenant', %5$L, now())$$,
   'status = status', $$delete from public.erasure_requests where id = %2$L$$, true),
  ('tenant_data_policy',
   $$insert into public.tenant_data_policy (tenant_id) values (%1$L) on conflict (tenant_id) do nothing$$,
   'real_data_allowed = real_data_allowed', $$delete from public.tenant_data_policy where tenant_id = %1$L$$, false),
  ('claim_reviews',
   $$with c as (insert into public.claims (id, tenant_id, company_id, predicate, value, confidence) values (%2$L, %1$L, %3$L, 'exports_to', 'Generic value', 'low') returning id)
     insert into public.claim_reviews (id, tenant_id, claim_id, decision, confidence, self_review) select %2$L, %1$L, c.id, 'accepted', 'low', false from c$$,
   'decision = decision', $$delete from public.claim_reviews where id = %2$L$$, true),
  -- T008. Enquiries are inserted by Owner / Admin / Sales (already scrubbed: app.text_has_contact); requirements and their fields are written
  -- only by the definer functions, so no role inserts, updates or deletes them directly.
  ('enquiries',
   $$insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, subject, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Saree enquiry', 'Need 20 kanjivaram sarees by 15 November')$$,
   'archived_at = archived_at', $$delete from public.enquiries where id = %2$L$$, true),
  ('requirements',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id)
     insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e$$,
   'status = status', $$delete from public.requirements where id = %2$L$$, true),
  ('requirement_fields',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id)
     insert into public.requirement_fields (id, tenant_id, requirement_id, line_no, field_key, value_int, basis, certainty, quote, quote_start, quote_end) select %2$L, %1$L, r.id, 1, 'quantity', 20, 'piece', 'stated', '20 kanjivaram sarees', 5, 25 from r$$,
   'state = state', $$delete from public.requirement_fields where id = %2$L$$, true),
  -- T009 part 1. Reference-data versions are written ONLY by the definer functions (Owner / Admin + aal2); nobody updates or deletes them; a
  -- Viewer reads none of them. The fixtures build their parents inside one statement (a CTE chain).
  ('price_lists',
   $$insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list')$$,
   'name = name', $$delete from public.price_lists where id = %2$L$$, true),
  ('price_list_versions',
   $$with l as (insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list') returning id)
     insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256) select %2$L, %1$L, l.id, 1, current_date, 1, repeat('0', 64) from l$$,
   'version_no = version_no', $$delete from public.price_list_versions where id = %2$L$$, true),
  ('price_list_items',
   $$with l as (insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list') returning id),
          v as (insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256) select %2$L, %1$L, l.id, 1, current_date, 1, repeat('0', 64) from l returning id)
     insert into public.price_list_items (id, tenant_id, version_id, product_id, sku, name, unit_price_paise, minimum_order_quantity, tax_bps) select %2$L, %1$L, v.id, (select id from public.products where tenant_id = %1$L order by id limit 1), 'G-ITEM', 'Generic item', 1000, 1, 0 from v$$,
   'sku = sku', $$delete from public.price_list_items where id = %2$L$$, false),
  ('price_list_breaks',
   $$with l as (insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list') returning id),
          v as (insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256) select %2$L, %1$L, l.id, 1, current_date, 1, repeat('0', 64) from l returning id),
          i as (insert into public.price_list_items (id, tenant_id, version_id, product_id, sku, name, unit_price_paise, minimum_order_quantity, tax_bps) select %2$L, %1$L, v.id, (select id from public.products where tenant_id = %1$L order by id limit 1), 'G-ITEM', 'Generic item', 1000, 1, 0 from v returning id)
     insert into public.price_list_breaks (id, tenant_id, item_id, min_qty, unit_price_paise) select %2$L, %1$L, i.id, 5, 900 from i$$,
   'min_qty = min_qty', $$delete from public.price_list_breaks where id = %2$L$$, false),
  ('quote_policy_versions',
   $$insert into public.quote_policy_versions (id, tenant_id, version_no, effective_from, discount_ceiling_bps, shipping_flat_fee_paise, shipping_tax_bps, validity_days, new_advance_bps, repeat_advance_bps, new_net_days, repeat_net_days, gst_rate_bps, gst_effective_from, seller_state, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.quote_policy_versions where tenant_id = %1$L), current_date, 0, 0, 0, 15, 0, 0, 30, 30, 500, current_date, 'TS', repeat('1', 64))$$,
   'version_no = version_no', $$delete from public.quote_policy_versions where id = %2$L$$, true),
  ('mapper_config_versions',
   $$insert into public.mapper_config_versions (id, tenant_id, version_no, effective_from, config, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.mapper_config_versions where tenant_id = %1$L), current_date, '{}'::jsonb, repeat('2', 64))$$,
   'version_no = version_no', $$delete from public.mapper_config_versions where id = %2$L$$, true),
  -- manual-price slice 1: written only by public.save_item_type (no client write grant)
  ('item_types',
   $$insert into public.item_types (id, tenant_id, code, name) values (%2$L, %1$L, 'G-' || left(%2$L, 8), 'Generic item type')$$,
   'name = name', $$delete from public.item_types where id = %2$L$$, true),
  -- T009 part 2. Picks are written by pick_requirement_line_product, quotes and lines by the quote functions: no role inserts, updates or deletes them
  -- directly, and a Viewer reads none of them. The fixtures build their parents in one statement (a CTE chain); the quote is REJECTED so that the
  -- partial unique indexes (one draft, one approved per requirement) never meet a second generic insert.
  ('requirement_line_picks',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id)
     insert into public.requirement_line_picks (id, tenant_id, requirement_id, line_no, product_id, qty, sale_unit, decided_by) select %2$L, %1$L, r.id, 1, (select id from public.products where tenant_id = %1$L order by id limit 1), 1, 'piece', %5$L from r$$,
   'qty = qty', $$delete from public.requirement_line_picks where id = %2$L$$, false),
  ('quotes',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          l as (insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list') returning id),
          v as (insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256) select %2$L, %1$L, l.id, 1, current_date, 1, repeat('0', 64) from l returning id),
          p as (insert into public.quote_policy_versions (id, tenant_id, version_no, effective_from, discount_ceiling_bps, shipping_flat_fee_paise, shipping_tax_bps, validity_days, new_advance_bps, repeat_advance_bps, new_net_days, repeat_net_days, gst_rate_bps, gst_effective_from, seller_state, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.quote_policy_versions where tenant_id = %1$L), current_date, 0, 0, 0, 15, 0, 0, 30, 30, 500, current_date, 'TS', repeat('1', 64)) returning id)
     insert into public.quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, price_list_version_id, policy_version_id, engine_version, request_text, result_text, canonical_hash, customer_kind, delivery_state, gst_supply, as_of, valid_until, due_date, merchandise_net_paise, item_tax_paise, shipping_net_paise, shipping_tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', v.id, p.id, '1.1.0', '{}', '{}', repeat('3', 64), 'new', 'TS', 'intra_state', current_date, current_date, current_date, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, v, p$$,
   'status = status', $$delete from public.quotes where id = %2$L$$, true),
  ('quote_lines',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          l as (insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list') returning id),
          v as (insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256) select %2$L, %1$L, l.id, 1, current_date, 1, repeat('0', 64) from l returning id),
          p as (insert into public.quote_policy_versions (id, tenant_id, version_no, effective_from, discount_ceiling_bps, shipping_flat_fee_paise, shipping_tax_bps, validity_days, new_advance_bps, repeat_advance_bps, new_net_days, repeat_net_days, gst_rate_bps, gst_effective_from, seller_state, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.quote_policy_versions where tenant_id = %1$L), current_date, 0, 0, 0, 15, 0, 0, 30, 30, 500, current_date, 'TS', repeat('1', 64)) returning id),
          z as (insert into public.quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, price_list_version_id, policy_version_id, engine_version, request_text, result_text, canonical_hash, customer_kind, delivery_state, gst_supply, as_of, valid_until, due_date, merchandise_net_paise, item_tax_paise, shipping_net_paise, shipping_tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', v.id, p.id, '1.1.0', '{}', '{}', repeat('3', 64), 'new', 'TS', 'intra_state', current_date, current_date, current_date, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, v, p returning id)
     insert into public.quote_lines (id, tenant_id, quote_id, line_no, requirement_line_no, product_id, sku, name, sale_unit, qty, unit_price_applied_paise, line_subtotal_paise, net_paise, tax_paise, gross_paise, tax_bps) select %2$L, %1$L, z.id, 1, 1, (select id from public.products where tenant_id = %1$L order by id limit 1), 'G-LINE', 'Generic line', 'piece', 1, 100, 100, 100, 5, 105, 500 from z$$,
   'sku = sku', $$delete from public.quote_lines where id = %2$L$$, false),
  -- Order conversion (ADR 0021). Policy versions, orders and events are written by the order functions: no role inserts, updates or deletes them directly, and a Viewer reads none of
  -- them. The fixtures build their parents in one statement (a CTE chain, as for quotes); the quote is REJECTED so the quote indexes never meet a second generic insert.
  ('order_policy_versions',
   $$insert into public.order_policy_versions (id, tenant_id, version_no, effective_from, advance_required, dispatch_requires_advance, cancel_allowed_until_state, allow_zero_value_orders, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.order_policy_versions where tenant_id = %1$L), current_date, true, true, 'in_preparation', false, repeat('4', 64))$$,
   'version_no = version_no', $$delete from public.order_policy_versions where id = %2$L$$, true),
  ('orders',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          l as (insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list') returning id),
          v as (insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256) select %2$L, %1$L, l.id, 1, current_date, 1, repeat('0', 64) from l returning id),
          p as (insert into public.quote_policy_versions (id, tenant_id, version_no, effective_from, discount_ceiling_bps, shipping_flat_fee_paise, shipping_tax_bps, validity_days, new_advance_bps, repeat_advance_bps, new_net_days, repeat_net_days, gst_rate_bps, gst_effective_from, seller_state, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.quote_policy_versions where tenant_id = %1$L), current_date, 0, 0, 0, 15, 0, 0, 30, 30, 500, current_date, 'TS', repeat('1', 64)) returning id),
          z as (insert into public.quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, price_list_version_id, policy_version_id, engine_version, request_text, result_text, canonical_hash, customer_kind, delivery_state, gst_supply, as_of, valid_until, due_date, merchandise_net_paise, item_tax_paise, shipping_net_paise, shipping_tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', v.id, p.id, '1.1.0', '{}', '{}', repeat('3', 64), 'new', 'TS', 'intra_state', current_date, current_date, current_date, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, v, p returning id),
          op as (insert into public.order_policy_versions (id, tenant_id, version_no, effective_from, advance_required, dispatch_requires_advance, cancel_allowed_until_state, allow_zero_value_orders, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.order_policy_versions where tenant_id = %1$L), current_date, true, true, 'in_preparation', false, repeat('4', 64)) returning id),
          o as (insert into public.orders (id, tenant_id, order_no, quote_id, enquiry_id, requirement_id, lead_id, order_total_paise, advance_paise, valid_until, policy_version_id)
                select %2$L, %1$L, (select coalesce(max(order_no), 0) + 1 from public.orders where tenant_id = %1$L), z.id, e.id, r.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 0, 0, current_date, op.id from z, e, r, op returning id)
     select 1 from o$$,
   'state = state', $$delete from public.orders where id = %2$L$$, true),
  ('order_events',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          l as (insert into public.price_lists (id, tenant_id, name) values (%2$L, %1$L, 'Generic price list') returning id),
          v as (insert into public.price_list_versions (id, tenant_id, price_list_id, version_no, effective_from, item_count, content_sha256) select %2$L, %1$L, l.id, 1, current_date, 1, repeat('0', 64) from l returning id),
          p as (insert into public.quote_policy_versions (id, tenant_id, version_no, effective_from, discount_ceiling_bps, shipping_flat_fee_paise, shipping_tax_bps, validity_days, new_advance_bps, repeat_advance_bps, new_net_days, repeat_net_days, gst_rate_bps, gst_effective_from, seller_state, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.quote_policy_versions where tenant_id = %1$L), current_date, 0, 0, 0, 15, 0, 0, 30, 30, 500, current_date, 'TS', repeat('1', 64)) returning id),
          z as (insert into public.quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, price_list_version_id, policy_version_id, engine_version, request_text, result_text, canonical_hash, customer_kind, delivery_state, gst_supply, as_of, valid_until, due_date, merchandise_net_paise, item_tax_paise, shipping_net_paise, shipping_tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', v.id, p.id, '1.1.0', '{}', '{}', repeat('3', 64), 'new', 'TS', 'intra_state', current_date, current_date, current_date, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, v, p returning id),
          op as (insert into public.order_policy_versions (id, tenant_id, version_no, effective_from, advance_required, dispatch_requires_advance, cancel_allowed_until_state, allow_zero_value_orders, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.order_policy_versions where tenant_id = %1$L), current_date, true, true, 'in_preparation', false, repeat('4', 64)) returning id),
          o as (insert into public.orders (id, tenant_id, order_no, quote_id, enquiry_id, requirement_id, lead_id, order_total_paise, advance_paise, valid_until, policy_version_id)
                select %2$L, %1$L, (select coalesce(max(order_no), 0) + 1 from public.orders where tenant_id = %1$L), z.id, e.id, r.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 0, 0, current_date, op.id from z, e, r, op returning id)
     insert into public.order_events (id, tenant_id, order_id, seq, type, prior_state, new_state, occurred_at) select %2$L, %1$L, o.id, 1, 'created', null, 'quote_approved', now() from o$$,
   'seq = seq', $$delete from public.order_events where id = %2$L$$, false),
  -- T010 part 2. Policy versions, touches, drafts and question drafts are written by the follow-up functions: no role inserts, updates or deletes them directly, and a Viewer reads none of them.
  ('followup_policy_versions',
   $$insert into public.followup_policy_versions (id, tenant_id, version_no, effective_from, gap_days, max_touches, quiet_start, quiet_end, allowed_weekdays, holidays, min_gap_hours, recipient_utc_offset_minutes, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.followup_policy_versions where tenant_id = %1$L), current_date, '{3}', 2, '21:00', '09:00', '{0,1,2,3,4,5}', '{}', 24, 330, repeat('0', 64))$$,
   'version_no = version_no', $$delete from public.followup_policy_versions where id = %2$L$$, true),
  ('lead_touches',
   $$insert into public.lead_touches (id, tenant_id, lead_id, direction, channel, occurred_at) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'in', 'email', now())$$,
   'channel = channel', $$delete from public.lead_touches where id = %2$L$$, false),
  ('followup_drafts',
   $$with p as (insert into public.followup_policy_versions (id, tenant_id, version_no, effective_from, gap_days, max_touches, quiet_start, quiet_end, allowed_weekdays, holidays, min_gap_hours, recipient_utc_offset_minutes, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.followup_policy_versions where tenant_id = %1$L), current_date, '{3}', 2, '21:00', '09:00', '{0,1,2,3,4,5}', '{}', 24, 330, repeat('0', 64)) returning id),
          l as (select id, contact_id from public.leads where tenant_id = %1$L and contact_id is not null order by id limit 1)
     insert into public.followup_drafts (id, tenant_id, lead_id, contact_id, touch_number, channel, template_code, body, policy_version_id, engine_version, request_text, result_text, canonical_hash, state_hash, as_of)
     select %2$L, %1$L, l.id, l.contact_id, (select coalesce(max(touch_number), 1) + 1 from public.followup_drafts where tenant_id = %1$L), 'email', 'followup_gentle', 'Synthetic generic draft body text', p.id, '1.0.0', '{}', '{}', repeat('1', 64), repeat('2', 64), now() from p, l$$,
   'status = status', $$delete from public.followup_drafts where id = %2$L$$, true),
  ('question_drafts',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id)
     insert into public.question_drafts (id, tenant_id, requirement_id, line_no, question_code, question_text) select %2$L, %1$L, r.id, 0, 'missing_quantity', 'How many pieces do you need?' from r$$,
   'status = status', $$delete from public.question_drafts where id = %2$L$$, true),
  ('memberships',
   $$insert into public.memberships (tenant_id, user_id, role) values (%1$L, %5$L, 'viewer')$$,
   'role = role', $$delete from public.memberships where tenant_id = %1$L and user_id = %5$L$$, false),
  ('audit_events',
   $$insert into public.audit_events (tenant_id, actor_type, action, entity_type) values (%1$L, 'system', 'test.generic', 'test')$$,
   'action = action', $$delete from public.audit_events where tenant_id = %1$L$$, false);

--                                           select insert update delete
-- job AG: the Main agent's tables. A chat is private to the person who started it, so a fixture row made by an unaffiliated user is readable by no role.
insert into tests.tenant_table_registry (table_name, insert_sql, update_set, delete_sql, keyset_index_required) values
  -- job AT: the outbox. Written only by SECURITY DEFINER functions; the fixture builder inserts a message that waits for approval (the only states a row may start in besides queued and blocked).
  ('outbox_settings',
   $$insert into public.outbox_settings (tenant_id) values (%1$L) on conflict (tenant_id) do update set per_customer_daily_limit = 3$$,
   'per_customer_daily_limit = per_customer_daily_limit', $$delete from public.outbox_settings where tenant_id = %1$L$$, false),
  -- job CA: the shop's own GSTIN; one row per business, written only by public.business_profile_set
  ('business_profile',
   $$insert into public.business_profile (tenant_id, gstin) values (%1$L, null) on conflict (tenant_id) do update set gstin = null$$,
   'gstin = gstin', $$delete from public.business_profile where tenant_id = %1$L$$, false),
  -- job CK: custom fields. Definitions and values are written only by SECURITY DEFINER functions (no role inserts, updates or deletes directly); a value row is built with its own definition in the same statement
  ('custom_field_defs',
   $$insert into public.custom_field_defs (id, tenant_id, entity, code, label, kind, source) values (%2$L, %1$L, 'contact', 'g_' || left(replace(%2$L, '-', ''), 12), '{"en": "Generic field"}'::jsonb, 'text', 'owner')$$,
   'required = required', $$delete from public.custom_field_defs where id = %2$L$$, false),
  ('custom_field_values',
   $$with d as (insert into public.custom_field_defs (id, tenant_id, entity, code, label, kind, source) values (%2$L, %1$L, 'contact', 'v_' || left(replace(%2$L, '-', ''), 12), '{"en": "Generic value field"}'::jsonb, 'text', 'owner') returning id)
     insert into public.custom_field_values (id, tenant_id, field_id, entity, contact_id, value_text) select %2$L, %1$L, d.id, 'contact', %4$L, 'generic' from d$$,
   'entity = entity', $$delete from public.custom_field_values where id = %2$L$$, false),
  ('outbox_messages',
   $$insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by)
     select %2$L, %1$L, l.id, l.contact_id, 'whatsapp', 'Synthetic generic message', 'en', 'info', 'needs_approval', 'category_other', repeat('1', 64), %5$L
       from (select id, contact_id from public.leads where tenant_id = %1$L order by id limit 1) l$$,
   'status = status', $$delete from public.outbox_messages where id = %2$L$$, true),
  ('call_requests',
   $$insert into public.call_requests (id, tenant_id, lead_id, contact_id, reason, script_draft, language, request_sha256, requested_by)
     select %2$L, %1$L, l.id, l.contact_id, 'Synthetic reason', 'Synthetic script', 'en', repeat('2', 64), %5$L
       from (select id, contact_id from public.leads where tenant_id = %1$L order by id limit 1) l$$,
   'status = status', $$delete from public.call_requests where id = %2$L$$, true),
  -- job AS: store visits. Written only by SECURITY DEFINER functions; every member of the business reads.
  ('store_settings',
   $$insert into public.store_settings (tenant_id, weekly_hours) values (%1$L, app.visit_default_hours()) on conflict (tenant_id) do update set slot_minutes = 30$$,
   'slot_minutes = slot_minutes', $$delete from public.store_settings where tenant_id = %1$L$$, false),
  ('store_staff',
   $$insert into public.store_staff (id, tenant_id, name, created_by) values (%2$L, %1$L, 'Synthetic staff', %5$L)$$,
   'active = active', $$delete from public.store_staff where id = %2$L$$, true),
  ('phone_kyc',
   $$insert into public.phone_kyc (id, tenant_id, doc_kind, status, created_by) values (%2$L, %1$L, 'gst', 'rejected', %5$L)$$,   -- rejected: the one-live-application index never meets a second generic insert
   'status = status', $$delete from public.phone_kyc where id = %2$L$$, true),
  ('booking_offers',
   $$insert into public.booking_offers (id, tenant_id, lead_id, language, slots, expires_at)
     select %2$L, %1$L, l.id, 'en', '[{"n": 1, "date": "2026-10-06", "start": "11:00"}]'::jsonb, now() + interval '30 minutes'
       from (select id from public.leads where tenant_id = %1$L order by id limit 1) l$$,
   'state = state', $$delete from public.booking_offers where id = %2$L$$, true),
  ('store_visits',
   $$insert into public.store_visits (id, tenant_id, lead_id, contact_id, visit_date, starts_at, ends_at, request_sha256, created_by)
     select %2$L, %1$L, l.id, l.contact_id, date '2026-10-06', timestamptz '2026-10-06 11:00+05:30', timestamptz '2026-10-06 11:30+05:30', repeat('6', 64), %5$L
       from (select id, contact_id from public.leads where tenant_id = %1$L order by id limit 1) l$$,
   'status = status', $$delete from public.store_visits where id = %2$L$$, true),
  -- job AW: the scheduler. Written only by SECURITY DEFINER functions (the worker's principal); Owner and Admin read (visit_reminders: Sales too).
  ('scheduler_settings',
   $$insert into public.scheduler_settings (tenant_id) values (%1$L) on conflict (tenant_id) do update set no_show_after_minutes = 30$$,
   'no_show_after_minutes = no_show_after_minutes', $$delete from public.scheduler_settings where tenant_id = %1$L$$, false),
  ('visit_reminders',
   $$insert into public.visit_reminders (id, tenant_id, visit_id, kind, for_starts_at, message_id)
     select %2$L, %1$L, v.id, 'heads_up', v.starts_at + make_interval(secs => mod(abs(hashtext(%2$L)), 1000000)), m.id
       from (select id, starts_at from public.store_visits where tenant_id = %1$L order by id limit 1) v, (select id from public.outbox_messages where tenant_id = %1$L order by id limit 1) m$$,
   'kind = kind', $$delete from public.visit_reminders where id = %2$L$$, false),
  ('scheduler_runs',
   $$insert into public.scheduler_runs (id, tenant_id, run_at, sent) values (%2$L, %1$L, timestamptz '2026-10-06 11:00+05:30', 1)$$,
   'sent = sent', $$delete from public.scheduler_runs where id = %2$L$$, false),
  -- job AY: the catalogue and the photos of a message. Written only by SECURITY DEFINER functions; every member reads the catalogue.
  ('catalogue_items',
   $$insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, created_by) values (%2$L, %1$L, 'Synthetic saree', 'soft_silk', array['red'], '5k_10k', %5$L)$$,
   'name = name', $$delete from public.catalogue_items where id = %2$L$$, false),
  -- 25 Nov 2026: what a business sells in the services / courses / properties / price-list styles. Written only by SECURITY DEFINER functions; every member reads.
  ('sell_categories',
   $$insert into public.sell_categories (id, tenant_id, name, created_by) values (%2$L, %1$L, 'Synthetic category ' || left(%2$L, 8), %5$L)$$,
   'name = name', $$delete from public.sell_categories where id = %2$L$$, false),
  ('sell_entries',
   $$insert into public.sell_entries (id, tenant_id, style, name, data, created_by) values (%2$L, %1$L, 'services', 'Synthetic service', '{}'::jsonb, %5$L)$$,
   'name = name', $$delete from public.sell_entries where id = %2$L$$, false),
  -- 998870: which quote-store product stands for which catalogue item or entry. Written only by app.quote_prices_follow; every member reads. The fixture makes its own product.
  ('price_item_links',
   $$with p as (insert into public.products (id, tenant_id, sku, name) values (%2$L, %1$L, 'LINK-' || left(%2$L, 8), 'Synthetic linked product') returning id)
     insert into public.price_item_links (id, tenant_id, kind, item_id, product_id) select %2$L, %1$L, 'catalogue', %2$L, p.id from p$$,
   'kind = kind', $$delete from public.price_item_links where id = %2$L$$, false),
  ('ai_employees',
   $$insert into public.ai_employees (id, tenant_id, name, role_code, created_by) values (%2$L, %1$L, 'Synthetic ' || left(%2$L, 6), 'custom', %5$L)$$,
   'name = name', $$delete from public.ai_employees where id = %2$L$$, false),
  ('ai_employee_voices',
   $$with e as (insert into public.ai_employees (id, tenant_id, name, role_code, created_by) values (gen_random_uuid(), %1$L, 'Synthetic ' || left(%2$L, 6), 'custom', %5$L) returning id)
     insert into public.ai_employee_voices (id, tenant_id, employee_id, language, voice_code) select %2$L, %1$L, e.id, 'en', 'en-synthetic' from e$$,
   'voice_code = voice_code', $$delete from public.ai_employee_voices where id = %2$L$$, false),
  ('sell_lists',
   $$insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (%2$L, %1$L, 'Synthetic list ' || left(%2$L, 8), 'other', %5$L)$$,
   'name = name', $$delete from public.sell_lists where id = %2$L$$, false),
  ('sell_list_columns',
   $$with l as (insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (gen_random_uuid(), %1$L, 'Synthetic list ' || left(%2$L, 8), 'other', %5$L) returning id)
     insert into public.sell_list_columns (id, tenant_id, list_id, key, label, type) select %2$L, %1$L, l.id, 'synthetic', 'Synthetic', 'text' from l$$,
   'label = label', $$delete from public.sell_list_columns where id = %2$L$$, false),
  ('sell_list_rows',
   $$with l as (insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (gen_random_uuid(), %1$L, 'Synthetic list ' || left(%2$L, 8), 'other', %5$L) returning id)
     insert into public.sell_list_rows (id, tenant_id, list_id, name, created_by) select %2$L, %1$L, l.id, 'Synthetic row', %5$L from l$$,
   'name = name', $$delete from public.sell_list_rows where id = %2$L$$, false),
  ('sell_list_imports',
   $$with l as (insert into public.sell_lists (id, tenant_id, name, kind, created_by) values (gen_random_uuid(), %1$L, 'Synthetic list ' || left(%2$L, 8), 'other', %5$L) returning id)
     insert into public.sell_list_imports (id, tenant_id, list_id, label, mapping, created_by) select %2$L, %1$L, l.id, 'Synthetic mapping', '{}'::jsonb, %5$L from l$$,
   'label = label', $$delete from public.sell_list_imports where id = %2$L$$, false),
  ('catalogue_photos',
   $$with i as (insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, created_by) values (gen_random_uuid(), %1$L, 'Synthetic saree', 'soft_silk', array['red'], '5k_10k', %5$L) returning id)
     insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
     select %2$L, %1$L, i.id, 1, app.catalogue_bucket(%1$L), i.id::text || '/' || %2$L || '.jpg', i.id::text || '/' || %2$L || '_t.jpg', 640, 640, 1000, 100, %5$L from i$$,
   'position = position', $$delete from public.catalogue_photos where id = %2$L$$, false),
  -- job BB: the events of a message. Written only by the trigger on the message row; the fixture row is a step on the tenant's first message.
  ('outbox_events',
   $$with m as (insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by)
                select gen_random_uuid(), %1$L, l.id, l.contact_id, 'whatsapp', 'Synthetic generic message', 'en', 'info', 'needs_approval', 'category_other', repeat('1', 64), %5$L
                  from (select id, contact_id from public.leads where tenant_id = %1$L order by id limit 1) l returning id)
     insert into public.outbox_events (id, tenant_id, message_id, kind, at, actor_kind) select %2$L, %1$L, m.id, 'queued', timestamptz '2026-10-06 11:00+05:30', 'system' from m$$,
   'kind = kind', $$delete from public.outbox_events where id = %2$L$$, false),
  ('outbox_message_media',
   $$with i as (insert into public.catalogue_items (id, tenant_id, name, fabric, colours, price_band, created_by) values (gen_random_uuid(), %1$L, 'Synthetic saree', 'soft_silk', array['red'], '5k_10k', %5$L) returning id),
          ph as (select gen_random_uuid() as pid),
          p as (insert into public.catalogue_photos (id, tenant_id, item_id, position, bucket, path, thumb_path, width, height, bytes, thumb_bytes, created_by)
                select ph.pid, %1$L, i.id, 1, app.catalogue_bucket(%1$L), i.id::text || '/' || ph.pid::text || '.jpg', i.id::text || '/' || ph.pid::text || '_t.jpg', 640, 640, 1000, 100, %5$L from i, ph returning id),
          m as (insert into public.outbox_messages (id, tenant_id, lead_id, contact_id, channel, body, language, category, status, reason, request_sha256, created_by)
                select gen_random_uuid(), %1$L, l.id, l.contact_id, 'whatsapp', 'Synthetic generic message', 'en', 'info', 'needs_approval', 'category_other', repeat('1', 64), %5$L
                  from (select id, contact_id from public.leads where tenant_id = %1$L order by id limit 1) l returning id)
     insert into public.outbox_message_media (id, tenant_id, message_id, photo_id, position) select %2$L, %1$L, m.id, p.id, 1 from m, p$$,
   'position = position', $$delete from public.outbox_message_media where id = %2$L$$, false),
  ('assistant_conversations',
   $$insert into public.assistant_conversations (id, tenant_id, created_by) values (%2$L, %1$L, %5$L)$$,
   'updated_at = updated_at', $$delete from public.assistant_conversations where id = %2$L$$, true),
  ('assistant_messages',
   $$with c as (insert into public.assistant_conversations (id, tenant_id, created_by) values (%2$L, %1$L, %5$L) returning id)
     insert into public.assistant_messages (id, tenant_id, conversation_id, seq, role, body, created_by) select %2$L, %1$L, c.id, 1, 'user', 'Generic question', %5$L from c$$,
   'body = body', $$delete from public.assistant_messages where id = %2$L$$, true),
  ('assistant_reply_drafts',
   $$with c as (insert into public.assistant_conversations (id, tenant_id, created_by) values (%2$L, %1$L, %5$L) returning id),
          r as (insert into public.agent_runs (id, tenant_id, started_by, agent_name, agent_version, conversation_id, expires_at, input_sha256) select %2$L, %1$L, %5$L, 'assistant', 'assistant-1', c.id, now() + interval '15 minutes', repeat('a', 64) from c returning id)
     insert into public.assistant_reply_drafts (id, tenant_id, conversation_id, run_id, lead_id, language, body, gloss_en, created_by)
       select %2$L, %1$L, %2$L, r.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'en', 'Thank you for your enquiry', 'Thank you for your enquiry', %5$L from r$$,
   'status = status', $$delete from public.assistant_reply_drafts where id = %2$L$$, true),
  -- job CN: sites, dues, material quotes and deliveries. Written only by definer functions: no role inserts, updates or deletes directly. The modules that guard them are OFF for the default pack the
  -- fixture tenants run, so 11 and 12 call tests.cn_guards_off() first (their own rules are proved in 96 to 99).
  ('customer_sites',
   $$insert into public.customer_sites (id, tenant_id, company_id, name, created_by) values (%2$L, %1$L, %3$L, 'Generic site', %5$L)$$,
   'name = name', $$delete from public.customer_sites where id = %2$L$$, true),
  -- job CP: the shared ledger (accounts and entries) replaced CN's two tables; each builder makes its own company so the one-account-per-party rule is never hit
  ('ledger_accounts',
   $$with c as (insert into public.companies (id, tenant_id, name) values (%2$L, %1$L, 'Ledger Co') returning id)
     insert into public.ledger_accounts (id, tenant_id, company_id) select %2$L, %1$L, c.id from c$$,
   'company_id = company_id', $$delete from public.ledger_accounts where id = %2$L$$, false),
  ('ledger_entries',
   $$with c as (insert into public.companies (id, tenant_id, name) values (%2$L, %1$L, 'Ledger Co') returning id),
          a as (insert into public.ledger_accounts (id, tenant_id, company_id) select %2$L, %1$L, c.id from c returning id)
     insert into public.ledger_entries (id, tenant_id, account_id, kind, direction, amount_paise, entry_date, due_date, invoice_no, source, recorded_by)
       select %2$L, %1$L, a.id, 'charge', 'debit', 1000, date '2026-10-01', date '2026-10-31', 'G-' || left(%2$L, 8), 'manual', %5$L from a$$,
   'amount_paise = amount_paise', $$delete from public.ledger_entries where id = %2$L$$, false),
  -- job CP: campaigns, their lists and steps, and the call list. Written only by definer functions; the modules that guard them are OFF for the default pack of the fixture tenants (tests 11 and 12 call
  -- tests.cn_guards_off() first); their own rules are proved in 100 to 103.
  ('campaigns',
   $$insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by) values (%2$L, %1$L, 'Generic campaign', 'payment_due', 'en', 'Payment of {{amount}} is due on {{due_date}}', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, %5$L)$$,
   'name = name', $$delete from public.campaigns where id = %2$L$$, true),
  ('campaign_recipients',
   $$with cmp as (insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by) values (%2$L, %1$L, 'Generic campaign', 'payment_due', 'en', 'Payment of {{amount}} is due on {{due_date}}', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, %5$L) returning id)
     insert into public.campaign_recipients (id, tenant_id, campaign_id, contact_id, lead_id, due_date, amount_paise, row_hash, created_by)
       select %2$L, %1$L, cmp.id, %4$L, (select l.id from public.leads l where l.tenant_id = %1$L order by l.id limit 1), date '2026-10-01', 1000, repeat('a', 64), %5$L from cmp$$,
   'row_hash = row_hash', $$delete from public.campaign_recipients where id = %2$L$$, false),
  ('campaign_steps',
   $$with cmp as (insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by) values (%2$L, %1$L, 'Generic campaign', 'payment_due', 'en', 'Payment of {{amount}} is due on {{due_date}}', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, %5$L) returning id),
          rcp as (insert into public.campaign_recipients (id, tenant_id, campaign_id, contact_id, lead_id, due_date, amount_paise, row_hash, created_by)
                    select %2$L, %1$L, cmp.id, %4$L, (select l.id from public.leads l where l.tenant_id = %1$L order by l.id limit 1), date '2026-10-01', 1000, repeat('a', 64), %5$L from cmp returning id)
     insert into public.campaign_steps (id, tenant_id, campaign_id, recipient_id, step_no, scheduled_for) select %2$L, %1$L, cmp.id, rcp.id, 1, now() + interval '1 day' from cmp, rcp$$,
   'step_no = step_no', $$delete from public.campaign_steps where id = %2$L$$, false),
  ('call_list_items',
   $$with cmp as (insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by) values (%2$L, %1$L, 'Generic campaign', 'payment_due', 'en', 'Payment of {{amount}} is due on {{due_date}}', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, %5$L) returning id),
          ld as (select l.id as lead_id from public.leads l where l.tenant_id = %1$L order by l.id limit 1),
          rcp as (insert into public.campaign_recipients (id, tenant_id, campaign_id, contact_id, lead_id, due_date, amount_paise, row_hash, created_by)
                    select %2$L, %1$L, cmp.id, %4$L, ld.lead_id, date '2026-10-01', 1000, repeat('a', 64), %5$L from cmp, ld returning id),
          cr as (insert into public.call_requests (id, tenant_id, lead_id, contact_id, reason, script_draft, language, request_sha256, requested_by)
                   select %2$L, %1$L, ld.lead_id, %4$L, 'Generic reason', 'Generic script', 'en', repeat('b', 64), %5$L from ld returning id)
     insert into public.call_list_items (id, tenant_id, campaign_id, recipient_id, call_request_id, lead_id, contact_id, step_no)
       select %2$L, %1$L, cmp.id, rcp.id, cr.id, ld.lead_id, %4$L, 1 from cmp, rcp, cr, ld$$,
   'attempts = attempts', $$delete from public.call_list_items where id = %2$L$$, true),
  -- recurring reminders (9 Dec 2026): the standing rule that makes one reminder campaign per due date; written only by its definer functions (no module guard on the table: the functions check the modules)
  ('recurring_reminders',
   $$insert into public.recurring_reminders (id, tenant_id, name, channel, language, message_text, repeat_unit, repeat_every, anchor_date, steps, contacts, request_sha256, created_by) values (%2$L, %1$L, 'Generic reminder', 'call', 'en', 'Hello {{name}}, a reminder for {{due_date}}', 'month', 1, date '2027-01-05', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, '[]'::jsonb, repeat('c', 64), %5$L)$$,
   'name = name', $$delete from public.recurring_reminders where id = %2$L$$, true),
  -- job DP part 4: call settings (one workspace row, optional campaign overrides) and the hand-over rules; written only by the Owner's functions, no module guard (every business type has calls)
  ('call_settings',
   $$insert into public.call_settings (id, tenant_id, campaign_id, settings, updated_by) values (%2$L, %1$L, null, '{}'::jsonb, %5$L) on conflict (tenant_id) where campaign_id is null do nothing$$,
   'settings = settings', $$delete from public.call_settings where tenant_id = %1$L$$, false),
  ('call_handover_rules',
   $$insert into public.call_handover_rules (id, tenant_id, topic, person_name, phone, updated_by) values (%2$L, %1$L, 'other', 'Generic Person', '+917000000001', %5$L) on conflict (tenant_id, topic) do nothing$$,
   'topic = topic', $$delete from public.call_handover_rules where tenant_id = %1$L$$, false),
  -- job DR / A1: the lead playbook, the knowledge sources and the facts (written only by the Owner's / Admin's functions; no module guard: every business type)
  ('lead_playbooks',
   $$insert into public.lead_playbooks (id, tenant_id, playbook, updated_by) values (%2$L, %1$L, '{}'::jsonb, %5$L) on conflict (tenant_id) do nothing$$,
   'playbook = playbook', $$delete from public.lead_playbooks where tenant_id = %1$L$$, false),
  ('knowledge_sources',
   $$insert into public.knowledge_sources (id, tenant_id, kind, title, text, chars, created_by) values (%2$L, %1$L, 'paste', 'Generic source', 'Generic text', 12, %5$L)$$,
   'title = title', $$delete from public.knowledge_sources where id = %2$L$$, false),
  ('knowledge_facts',
   $$insert into public.knowledge_facts (id, tenant_id, kind, text, created_by) values (%2$L, %1$L, 'other', 'Generic fact', %5$L)$$,
   'text = text', $$delete from public.knowledge_facts where id = %2$L$$, false),
  -- job DR / A2: 'integrations.lead_items' (a tenant ledger outside the public schema: no client can reach it, no audit trigger because of its volume, no personal data) is classified here by this note
  -- job DR / A2: lead sources and imports (written only by the intake functions; no module guard: every business type may receive leads)
  ('lead_sources',
   $$insert into public.lead_sources (id, tenant_id, kind, tag, label, token_hash, token_hint, created_by) values (%2$L, %1$L, 'webhook', 'webhook', 'Generic source', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), 'abcd', %5$L)$$,
   'label = label', $$delete from public.lead_sources where id = %2$L$$, true),
  ('lead_source_activity',
   $$with s as (insert into public.lead_sources (id, tenant_id, kind, tag, label, token_hash, token_hint, created_by) values (gen_random_uuid(), %1$L, 'webhook', 'webhook', 'Activity source', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), 'abcd', %5$L) returning id)
     insert into public.lead_source_activity (id, tenant_id, source_id, outcome, reason) select %2$L, %1$L, s.id, 'accepted', 'new_lead' from s$$,
   'reason = reason', $$delete from public.lead_source_activity where tenant_id = %1$L$$, false),
  ('lead_consents',
   $$insert into public.lead_consents (id, tenant_id, list_name, purpose, basis, how_collected, statement_version, confirmed_by) values (%2$L, %1$L, 'Generic list', 'Generic purpose', 'explicit_consent', 'Generic way', 'dr-2026-10-27', %5$L)$$,
   'list_name = list_name', $$delete from public.lead_consents where id = %2$L$$, false),
  ('lead_consent_evidence',
   $$insert into public.lead_consent_evidence (id, tenant_id, lead_id, contact_id, source_tag, form_id, leadgen_id, disclaimer_text, checkbox_key, ticked) values (%2$L, %1$L, %2$L, %4$L, 'meta_lead_ads', '1', left(regexp_replace(%2$L, '[^0-9]', '', 'g'), 29) || '1', 'Generic wording', 'consent', true)$$,
   'form_id = form_id', $$delete from public.lead_consent_evidence where id = %2$L$$, false),
  ('lead_intakes',
   $$insert into public.lead_intakes (id, tenant_id, import_id, part, kind, source_tag, content_sha, rows_read, counts, created_by) values (%2$L, %1$L, %2$L, 1, 'paste', 'pasted_list', repeat('7', 64), 1, '{}'::jsonb, %5$L)$$,
   'rows_read = rows_read', $$delete from public.lead_intakes where id = %2$L$$, true),
  ('lead_flags',
   $$insert into public.lead_flags (id, tenant_id, contact_id, flag, set_by) values (%2$L, %1$L, %4$L, 'dnd', 'import') on conflict do nothing$$,
   'flag = flag', $$delete from public.lead_flags where id = %2$L$$, false),
  ('lead_arrivals',
   $$insert into public.lead_arrivals (id, tenant_id, lead_id, contact_id, source_tag, kind) select %2$L, %1$L, l.id, %4$L, 'webhook', 'first' from public.leads l where l.tenant_id = %1$L order by l.id limit 1$$,
   'kind = kind', $$delete from public.lead_arrivals where id = %2$L$$, true),
  ('lead_source_costs',
   $$insert into public.lead_source_costs (tenant_id, source, cost_per_lead_paise, updated_by) values (%1$L, left(%2$L, 40), 100, %5$L) on conflict do nothing$$,
   'cost_per_lead_paise = cost_per_lead_paise', $$delete from public.lead_source_costs where tenant_id = %1$L and source = left(%2$L, 40)$$, false),
  ('lead_sheet_links',
   $$insert into public.lead_sheet_links (id, tenant_id, sheet_id, gid, mapping, header_sha, created_by) values (%2$L, %1$L, replace(%2$L, '-', 'a') || 'bcdefgh', null, '{}'::jsonb, repeat('8', 64), %5$L)$$,
   'status = status', $$delete from public.lead_sheet_links where id = %2$L$$, true),
  ('lead_unparsed',
   $$with s as (insert into public.lead_sources (id, tenant_id, kind, tag, label, token_hash, token_hint, created_by) values (gen_random_uuid(), %1$L, 'webhook', 'webhook', 'Generic source', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), 'abcd', %5$L) returning id) insert into public.lead_unparsed (id, tenant_id, source_id, body) select %2$L, %1$L, id, 'Generic mail' from s$$,
   'body = body', $$delete from public.lead_unparsed where id = %2$L$$, false),
  -- job DR A3: speed to lead and approve once (written only by the Owner's / the worker's functions; no module guard: every business type may reach out)
  ('outreach_policy',
   $$insert into public.outreach_policy (tenant_id, updated_by) values (%1$L, %5$L) on conflict (tenant_id) do nothing$$,
   'max_attempts = max_attempts', $$delete from public.outreach_policy where tenant_id = %1$L$$, false),
  ('outreach_batches',
   $$insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, plan_sha256, created_by) values (%2$L, %1$L, 'Generic batch', 'general', 'call', 'en', repeat('a', 64), %5$L)$$,
   'name = name', $$delete from public.outreach_batches where id = %2$L$$, false),
  ('outreach_rules',
   $$insert into public.outreach_rules (id, tenant_id, source, action, goal, channel, language, approved_by) values (%2$L, %1$L, 'g' || substr(md5(%2$L), 1, 12), 'call_within_minutes', 'general', 'call', 'en', %5$L)$$,
   'within_minutes = within_minutes', $$delete from public.outreach_rules where id = %2$L$$, false),
  ('outreach_items',
   $$with b as (insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, plan_sha256, created_by) values (%2$L, %1$L, 'Generic batch', 'general', 'call', 'en', repeat('a', 64), %5$L) returning id)
     insert into public.outreach_items (id, tenant_id, batch_id, contact_id, status) select %2$L, %1$L, b.id, %4$L, 'planned' from b$$,
   'status = status', $$delete from public.outreach_items where id = %2$L$$, false),
  ('outreach_attempts',
   $$with b as (insert into public.outreach_batches (id, tenant_id, name, goal, channel, language, plan_sha256, created_by) values (%2$L, %1$L, 'Generic batch', 'general', 'call', 'en', repeat('a', 64), %5$L) returning id),
          i as (insert into public.outreach_items (id, tenant_id, batch_id, contact_id, status) select %2$L, %1$L, b.id, %4$L, 'planned' from b returning id)
     insert into public.outreach_attempts (id, tenant_id, item_id, n, channel, result) select %2$L, %1$L, i.id, 1, 'call', 'no_answer' from i$$,
   'result = result', $$delete from public.outreach_attempts where id = %2$L$$, false),
  ('outreach_handoffs',
   $$insert into public.outreach_handoffs (id, tenant_id, contact_id, assigned_to, summary) values (%2$L, %1$L, %4$L, %5$L, 'Generic hand-off')$$,
   'summary = summary', $$delete from public.outreach_handoffs where id = %2$L$$, false),
  ('outcome_details',
   $$with o as (insert into public.outcomes (id, tenant_id, contact_id, kind, source_id, outcome, category, recorded_by_kind, recorded_by, occurred_at) values (%2$L, %1$L, %4$L, 'call', %2$L, 'unclear', 'call_back_later', 'person', %5$L, now()) returning id)
     insert into public.outcome_details (id, outcome_id, tenant_id, callback_at) select %2$L, o.id, %1$L, now() + interval '1 day' from o$$,
   'callback_at = callback_at', $$delete from public.outcome_details where outcome_id = %2$L$$, false),
  -- job DS: how the assistant talks, per language (written only by the Owner's function; no module guard: every business type talks)
  ('speaking_styles',
   $$insert into public.speaking_styles (id, tenant_id, language, style, region, updated_by) values (%2$L, %1$L, 'en', 'everyday_mixed', 'neutral', %5$L) on conflict (tenant_id, language) do nothing$$,
   'style = style', $$delete from public.speaking_styles where tenant_id = %1$L$$, false),
  -- job DM: the AI assistant's settings (one row per workspace; written only by the Owner's function)
  ('assistant_settings',
   $$insert into public.assistant_settings (tenant_id, assistant_name, voice_persona, main_language, auto_switch_language, allow_english_mixing, style, speed, may_answer_prices, may_book_visits, may_send_media, may_talk_dues, max_discount_percent, handover_owner_asked, handover_upset, call_days, call_from_minute, call_to_minute) values (%1$L, 'Generic', 'female_warm', 'te', true, true, 'warm', 1, true, true, true, true, 0, true, true, array[1], 600, 660) on conflict (tenant_id) do nothing$$,
   'max_discount_percent = max_discount_percent', $$delete from public.assistant_settings where tenant_id = %1$L$$, false),
  -- owner 15 Nov 2026: a price the assistant could not state (written only by the price_ask_* functions)
  ('price_asks',
   $$insert into public.price_asks (id, tenant_id, item, source) values (%2$L, %1$L, 'Generic price question', 'assistant')$$,
   'item = item', $$delete from public.price_asks where id = %2$L$$, false),
  ('unanswered_questions',
   $$insert into public.unanswered_questions (id, tenant_id, question, source, source_id) values (%2$L, %1$L, 'Generic question', 'call', %2$L)$$,
   'question = question', $$delete from public.unanswered_questions where id = %2$L$$, false),
  -- owner 19 Nov 2026: what the owner typed while a chat's 24-hour window was closed (written only by the queued_reply_* functions)
  ('queued_replies',
   $$insert into public.queued_replies (id, tenant_id, lead_id, client_id, body, language, status, continue_chat, created_by) select %2$L, %1$L, l.id, %2$L, 'Generic queued message', 'en', 'cancelled', 'already', %5$L from public.leads l where l.tenant_id = %1$L order by l.id limit 1$$,
   'body = body', $$delete from public.queued_replies where id = %2$L$$, true),
  -- JOBS S1 (20 Nov 2026): a job's own name and what it asks (written only by the job_meta_* functions), and its FAQs (written only by the job_faq_* functions); core, no module guard
  ('jobs_meta',
   $$insert into public.jobs_meta (id, tenant_id, kind, created_by) values (%2$L, %1$L, 'custom', %5$L)$$,
   'custom_name = custom_name', $$delete from public.jobs_meta where id = %2$L$$, false),
  -- JOBS, the plan card (21 Dec 2026): written only by the job_plan_* functions; core, no module guard
  ('job_plans',
   $$insert into public.job_plans (id, tenant_id, kind, language, created_by) values (%2$L, %1$L, 'followups', 'en', %5$L)$$,
   'search_area = search_area', $$delete from public.job_plans where id = %2$L$$, false),
  ('job_faqs',
   $$with m as (insert into public.jobs_meta (id, tenant_id, kind, created_by) values (%2$L, %1$L, 'custom', %5$L) returning id) insert into public.job_faqs (id, tenant_id, job_id, question, answer, created_by) select %2$L, %1$L, m.id, 'Generic question', 'Generic answer', %5$L from m$$,
   'question = question', $$delete from public.job_faqs where id = %2$L$$, false),
  -- job DM: outcomes (written only by the definer functions; no module guard, like the billing tables)
  ('outcomes',
   $$insert into public.outcomes (id, tenant_id, contact_id, kind, source_id, outcome, category, recorded_by_kind, recorded_by, occurred_at) values (%2$L, %1$L, %4$L, 'call', %2$L, 'unclear', null, 'person', %5$L, now())$$,
   'outcome = outcome', $$delete from public.outcomes where id = %2$L$$, false),
  -- job DP part 2: the marks-message send log (written only by the Owner's functions; guarded by the module `programmes`, which is OFF for the default pack of the fixture tenants: tests 11 and 12 call tests.cn_guards_off() first)
  -- job DR B1: tasks ("Ask Vijaya to do it") and their people (written only by the task functions; no module guard: every business type may give the assistant a task)
  ('assistant_context_versions',
   $$insert into public.assistant_context_versions (id, tenant_id, version, notes, change, created_by) values (%2$L, %1$L, 1 + abs(hashtext(%2$L) %% 1000000), 'Generic notes', 'edited', %5$L)$$,
   'notes = notes', $$delete from public.assistant_context_versions where id = %2$L$$, false),
  ('lead_website_forms',
   $$with s as (insert into public.lead_sources (id, tenant_id, kind, tag, label, token_hash, created_by) values (%2$L, %1$L, 'website_form', 'website_form', 'Generic website form', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), %5$L) returning id)
     insert into public.lead_website_forms (id, tenant_id, source_id, token) select %2$L, %1$L, s.id, substr(md5(%2$L), 1, 24) from s on conflict (tenant_id) do update set id = excluded.id, source_id = excluded.source_id, token = excluded.token$$,
   'token = token', $$delete from public.lead_website_forms where id = %2$L$$, false),
  ('lead_profiles',
   $$insert into public.lead_profiles (id, tenant_id, lead_id, need) select %2$L, %1$L, l.id, 'Generic need' from public.leads l where l.tenant_id = %1$L order by l.id limit 1 on conflict (tenant_id, lead_id) do update set id = excluded.id$$,
   'need = need', $$delete from public.lead_profiles where id = %2$L$$, false),
  ('lead_inbound_addresses',
   $$with s as (insert into public.lead_sources (id, tenant_id, kind, tag, label, token_hash, created_by) values (%2$L, %1$L, 'email_forward', 'webhook', 'Generic mail source', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), %5$L) returning id)
     insert into public.lead_inbound_addresses (id, tenant_id, source_id, token) select %2$L, %1$L, s.id, substr(md5(%2$L), 1, 24) from s on conflict (tenant_id) do update set id = excluded.id, source_id = excluded.source_id, token = excluded.token$$,
   'token = token', $$delete from public.lead_inbound_addresses where id = %2$L$$, false),
  ('tasks',
   $$insert into public.tasks (id, tenant_id, instruction, language, created_by) values (%2$L, %1$L, 'Generic task', 'en', %5$L)$$,
   'status = status', $$delete from public.tasks where id = %2$L$$, false),
  ('task_contacts',
   $$with tk as (insert into public.tasks (id, tenant_id, instruction, language, created_by) values (%2$L, %1$L, 'Generic task', 'en', %5$L) returning id),
          ld as (select l.id as lead_id from public.leads l where l.tenant_id = %1$L order by l.id limit 1)
     insert into public.task_contacts (id, tenant_id, task_id, contact_id, lead_id) select %2$L, %1$L, tk.id, %4$L, ld.lead_id from tk, ld$$,
   'status = status', $$delete from public.task_contacts where id = %2$L$$, false),
  ('phone_numbers',
   $$insert into public.phone_numbers (id, tenant_id, number) values (%2$L, %1$L, '+91' || substr(translate(replace(%2$L::text, '-', ''), 'abcdef', '123456'), 1, 10))$$,
   'label = label', $$delete from public.phone_numbers where id = %2$L$$, false),
  ('phone_calls',
   $$insert into public.phone_calls (id, tenant_id, direction, provider) values (%2$L, %1$L, 'outbound', 'sandbox')$$,
   'state = state', $$delete from public.phone_calls where id = %2$L$$, false),
  -- 1 Dec 2026: the caller's number kept for a call-back; its call is built in the same statement (a CTE) and shares the id
  ('call_back_numbers',
   $$with c as (insert into public.phone_calls (id, tenant_id, direction, provider) values (%2$L, %1$L, 'inbound', 'sandbox') returning id) insert into public.call_back_numbers (id, call_id, tenant_id) select %2$L, id, %1$L from c$$,
   'on_do_not_call = on_do_not_call', $$delete from public.call_back_numbers where id = %2$L$$, false),
  -- 2 Dec 2026: after how many days the words said on calls are deleted (one row per workspace; no row = never)
  ('call_text_retention',
   $$insert into public.call_text_retention (tenant_id) values (%1$L) on conflict (tenant_id) do update set days = null$$,
   'days = days', $$delete from public.call_text_retention where tenant_id = %1$L$$, false),
  -- 26 Dec 2026: whether a caller who asks for a person is connected to the owner's phone (one row per workspace; no row = never)
  ('call_hand_over_settings',
   $$insert into public.call_hand_over_settings (tenant_id) values (%1$L) on conflict (tenant_id) do update set enabled = false$$,
   'enabled = enabled', $$delete from public.call_hand_over_settings where tenant_id = %1$L$$, false),
  -- 1 Dec 2026: send on request: the Owner's switches (one row per workspace) and the log of what was sent when a customer asked
  ('send_on_request_settings',
   $$insert into public.send_on_request_settings (tenant_id) values (%1$L) on conflict (tenant_id) do update set daily_limit = 5$$,
   'daily_limit = daily_limit', $$delete from public.send_on_request_settings where tenant_id = %1$L$$, false),
  ('send_on_request_log',
   $$with l as (insert into public.leads (id, tenant_id, company_id, contact_id) values (gen_random_uuid(), %1$L, %3$L, %4$L) returning id)
     insert into public.send_on_request_log (id, tenant_id, lead_id, kind, outcome) select %2$L, %1$L, l.id, 'photos', 'sent' from l$$,
   'outcome = outcome', $$delete from public.send_on_request_log where id = %2$L$$, false),
  -- 2 Dec 2026: an employee that calls people the owner chose: the goal (one row per employee) and the call list (one row per person)
  ('employee_call_goals',
   $$with e as (insert into public.ai_employees (id, tenant_id, name, role_code, created_by) values (gen_random_uuid(), %1$L, 'Synthetic ' || left(%2$L, 6), 'custom', %5$L) returning id)
     insert into public.employee_call_goals (id, tenant_id, employee_id, goal) select %2$L, %1$L, e.id, 'Synthetic goal' from e$$,
   'goal = goal', $$delete from public.employee_call_goals where id = %2$L$$, false),
  ('employee_call_people',
   $$with e as (insert into public.ai_employees (id, tenant_id, name, role_code, created_by) values (gen_random_uuid(), %1$L, 'Synthetic ' || left(%2$L, 6), 'custom', %5$L) returning id)
     insert into public.employee_call_people (id, tenant_id, employee_id, name, phone) select %2$L, %1$L, e.id, 'Synthetic person', '+919000000000' from e$$,
   'name = name', $$delete from public.employee_call_people where id = %2$L$$, false),
  -- 2 Dec 2026: the one-sentence setup (Tell, Review, Approve)
  ('setup_flows',
   $$with e as (insert into public.ai_employees (id, tenant_id, name, role_code, created_by) values (gen_random_uuid(), %1$L, 'Synthetic ' || left(%2$L, 6), 'custom', %5$L) returning id)
     insert into public.setup_flows (id, tenant_id, employee_id, created_by, sentence) select %2$L, %1$L, e.id, %5$L, 'Synthetic setup sentence' from e$$,
   'state = state', $$delete from public.setup_flows where id = %2$L$$, false),
  -- Lead Finder (ADR 0119): written only by the lead finder functions
  ('lead_finder_settings',
   $$insert into public.lead_finder_settings (tenant_id) values (%1$L) on conflict (tenant_id) do update set fit_bar = 70$$,
   'fit_bar = fit_bar', $$delete from public.lead_finder_settings where tenant_id = %1$L$$, false),
  ('prospect_searches',
   $$insert into public.prospect_searches (id, tenant_id, query, max_results, provider, sku, source_label) values (%2$L, %1$L, 'Generic search', 20, 'fixture', 'fixture', 'Generic')$$,
   'state = state', $$delete from public.prospect_searches where id = %2$L$$, true),
  ('prospects',
   $$insert into public.prospects (id, tenant_id, name, name_key, source, source_label, place_id) values (%2$L, %1$L, 'Generic shop', 'generic shop', 'fixture', 'Generic', 'fx_' || %2$L)$$,
   'status = status', $$delete from public.prospects where id = %2$L$$, true),
  -- job assistant-does-the-work A2: the chat's files, the plan cards, the action log and what an import created. Written only by definer functions
  ('assistant_files',
   $$insert into public.assistant_files (id, tenant_id, created_by, name, content_type, kind, size_bytes, sha256, data, expires_at) values (%2$L, %1$L, %5$L, 'leads.csv', 'text/csv', 'sheet', 1, repeat('0', 64), '\x41'::bytea, now() + interval '1 hour')$$,
   'kind = kind', $$delete from public.assistant_files where id = %2$L$$, true),
  ('assistant_work_plans',
   $$insert into public.assistant_work_plans (id, tenant_id, message_id, requested_by, title, steps, expires_at) values (%2$L, %1$L, %2$L, %5$L, 'A plan', '[{"tool": "leads.list_leads"}]'::jsonb, now() + interval '10 minutes')$$,
   'status = status', $$delete from public.assistant_work_plans where id = %2$L$$, true),
  ('assistant_work_actions',
   $$with p as (insert into public.assistant_work_plans (id, tenant_id, message_id, requested_by, title, steps, expires_at) values (gen_random_uuid(), %1$L, %2$L, %5$L, 'A plan', '[{"tool": "leads.list_leads"}]'::jsonb, now() + interval '10 minutes') returning id)
     insert into public.assistant_work_actions (id, tenant_id, plan_id, step_no, tool, summary, requested_by, decided_by, message_id, status) select %2$L, %1$L, p.id, 1, 'leads.list_leads', 'Listed the leads', %5$L, %5$L, %2$L, 'done' from p$$,
   'status = status', $$delete from public.assistant_work_actions where id = %2$L$$, true),
  ('lead_intake_created',
   $$with l as (insert into public.leads (id, tenant_id, company_id, contact_id) values (gen_random_uuid(), %1$L, %3$L, %4$L) returning id)
     insert into public.lead_intake_created (id, tenant_id, import_id, contact_id, lead_id) select %2$L, %1$L, %2$L, %4$L, l.id from l$$,
   'created_at = created_at', $$delete from public.lead_intake_created where id = %2$L$$, false),
  -- a workspace's own keys (migration 20261231120000): WHERE the key is and the secure card's request, never a key. Written only by definer functions
  ('workspace_secrets',
   $$insert into public.workspace_secrets (id, tenant_id, kind, secret_name, last4, fingerprint, set_by) values (%2$L, %1$L, 'indiamart_key', 'sme-ws-' || %1$L || '-indiamart', 'A0sZ', '0123456789abcdef', %5$L) on conflict (tenant_id, kind) do update set id = excluded.id$$,
   'kind = kind', $$delete from public.workspace_secrets where id = %2$L$$, false),
  ('secret_requests',
   $$insert into public.secret_requests (id, tenant_id, kind, requested_by) values (%2$L, %1$L, 'indiamart_key', %5$L)$$,
   'kind = kind', $$delete from public.secret_requests where id = %2$L$$, true),
  -- Google Calendar sync (migration 20261231800000): the busy blocks (times only; written only by scheduler_gcal_busy_replace; a client sees at most the ids, Owner and Admin).
  -- 'integrations.google_calendar_links', 'integrations.google_event_links' and 'integrations.google_calendar_states' (outside the public schema: RLS forced, no client privileges, reached only through
  -- the definer functions; the link's google_email is personal data, docs/data-inventory.md) are classified here by this note
  -- Calendars in (migration 20261231992360): 'integrations.calendar_connections', 'integrations.calendar_bookings', 'integrations.calendar_event_links' and 'integrations.calendar_states' are outside the public schema
  -- as well (RLS forced, no client privileges, reached only through the calendar_* and scheduler_cal_* definer functions; no personal data: ids, closed words, times; docs/data-inventory.md) and are classified here by this note
  -- Connect with Facebook (migration 20261231994400): 'integrations.meta_lead_connections', 'integrations.meta_lead_states', 'integrations.meta_lead_inbox' and (994600) 'integrations.meta_lead_deletions' are outside the public schema (RLS forced, no
  -- client privileges, reached only through the meta_leads_* and scheduler_meta_leads_* definer functions; no token; docs/data-inventory.md; pgTAP 307 pins this) and are classified here by this note
  -- Instagram DMs (migrations 20261231994800, 994900): 'integrations.instagram_connections', 'integrations.instagram_states', 'integrations.instagram_people', 'integrations.instagram_replies' and 'integrations.instagram_events' are outside the public
  -- schema (RLS forced, no client privileges, reached only through the instagram_* and scheduler_instagram_* definer functions; no token; docs/data-inventory.md; pgTAP 311 pins this) and are classified here by this note
  -- WhatsApp coexistence (migration 20261231998030): 'integrations.wa_phone_messages' is outside the public schema (RLS forced, no client privileges, reached only through wa_ingest_phone_message and the conversation functions; the words
  -- are personal data, docs/data-inventory.md; removed when the contact is erased; pgTAP 370 pins this) and is classified here by this note
  -- "Get help" (migration 20261231997960): 'admin.help_settings' is one operator-set row, no workspace and no personal data
  -- Staff step-up (migration 20261231998055): 'admin.step_up_settings' is one operator-set row (whether a staff action asks for the authenticator code again), no workspace and no personal data
  -- Real-data door (migration 20261231998110): 'signup.real_data_acceptances' holds which workspace accepted which version of the platform statements (the workspace id and the Owner's id; in the signup schema, no client privilege, written only by public.real_data_door_accept; pgTAP 391 pins this)
  -- Promo codes (migration 20261231998060): 'pricing.promo_codes' is staff-made data (a code, its credit and limits, a staff note; no tenant column but an optional lock), and 'pricing.promo_redemptions' holds which business used which code (the business id and the person's id; no client privilege, written only by public.promo_redeem; pgTAP 387 pins this)
  ('calendar_busy',
   $$insert into public.calendar_busy (id, tenant_id, source, starts_at, ends_at) values (%2$L, %1$L, 'google', now() + interval '1 day', now() + interval '1 day 1 hour') on conflict (tenant_id, source, starts_at, ends_at) do update set id = excluded.id$$,
   'source = source', $$delete from public.calendar_busy where id = %2$L$$, false),
  -- how the assistant talks on calls (migration 20261231150000): one document per workspace, written only by talk_training_save
  ('talk_training',
   $$insert into public.talk_training (id, tenant_id, doc, updated_by) values (%2$L, %1$L, '{"address": "plain"}'::jsonb, %5$L) on conflict (tenant_id) do update set id = excluded.id$$,
   'doc = doc', $$delete from public.talk_training where id = %2$L$$, false),
  -- developer LIVE keys (migrations 20261231997200 and 20261231997300): 'integrations.developer_live_log' (the 12-month processing log: action, purpose, gate result, consent version and a hash of the number, never a name or a number; outside the public schema: RLS forced, no client privileges, no audit trigger because of its volume)
  -- is classified here by this note; 'integrations.developer_live_leads' (migration 20261231997820: which lead a live key made for which Idempotency-Key, ids only, kept 30 days; same rules) likewise; 'integrations.developer_live_switch' (one row, no tenant) and 'integrations.developer_live_refusals' (counters per key and minute) have no tenant_id of their own; pgTAP 332 and 333 pin all of it
  -- the developer API, D1: 'integrations.developer_api_usage' (a counter per key and minute outside the public schema: no client can reach it, no audit trigger because of its volume, no personal data) is classified here by this note
  -- the developer API, D2 (migration 20261231992100): 'integrations.developer_api_calls', 'integrations.developer_api_campaigns', 'integrations.developer_api_campaign_contacts' and 'integrations.developer_api_activity'
  -- (outside the public schema: RLS forced, no client privileges, no audit trigger because of their volume, no personal data; pgTAP 168 pins this) are classified here by this note
  -- the developer API, D1 (migration 20261231210000): keys (written only by developer_key_*), and the TEST sandbox leads (written only by developer_sandbox_lead_create, as the worker)
  ('developer_api_keys',
   $$insert into public.developer_api_keys (id, tenant_id, name, key_hash, prefix, last4, scopes, created_by) values (%2$L, %1$L, 'Generic key', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), 'sk_test_abcd', 'wxyz', array['leads:read'], %5$L)$$,
   'name = name', $$delete from public.developer_api_keys where id = %2$L$$, true),
  ('developer_sandbox_leads',
   $$with k as (insert into public.developer_api_keys (tenant_id, name, key_hash, prefix, last4, scopes, created_by) values (%1$L, 'Generic key', encode(sha256(convert_to(%2$L || 'k', 'UTF8')), 'hex'), 'sk_test_abcd', 'wxyz', array['leads:write'], %5$L) returning id)
     insert into public.developer_sandbox_leads (id, tenant_id, key_id, idem_key, body_sha, name, phone, consent, next_step) select %2$L, %1$L, k.id, 'idem', repeat('a', 64), 'Generic lead', '+919800000001', '{"given": true}'::jsonb, 'none' from k$$,
   'status = status', $$delete from public.developer_sandbox_leads where id = %2$L$$, true),
  -- outbound webhooks (migration 20261231992000): written only by webhook_endpoint_* (Owner or Admin) and, for the log, by the queueing triggers and the worker's webhook_delivery_record
  ('developer_live_access',
   $$insert into public.developer_live_access (tenant_id) values (%1$L) on conflict (tenant_id) do nothing$$,
   'status = status', $$delete from public.developer_live_access where tenant_id = %1$L$$, false),
  ('webhook_endpoints',
   $$insert into public.webhook_endpoints (id, tenant_id, url, events, secret_last4, created_by) values (%2$L, %1$L, 'https://hooks.example.com/generic', array['lead.created'], 'wxyz', %5$L)$$,
   'active = active', $$delete from public.webhook_endpoints where id = %2$L$$, true),
  ('webhook_deliveries',
   $$with e as (insert into public.webhook_endpoints (tenant_id, url, events, secret_last4, created_by) values (%1$L, 'https://hooks.example.com/generic', array['lead.created'], 'wxyz', %5$L) returning id)
     insert into public.webhook_deliveries (id, tenant_id, endpoint_id, event_id, event, subject_kind) select %2$L, %1$L, e.id, gen_random_uuid(), 'test.ping', 'test' from e$$,
   'status = status', $$delete from public.webhook_deliveries where id = %2$L$$, false),
  -- results into a business's own CRM or sheet (migration 20261231992330): written only by crm_connection_* (Owner or Admin) and, for the log, by the queueing function and the worker's crm_delivery_record
  -- the lawyer's opinion (migration 20261231992610): a complaint about a workspace's outbound calls, written only by call_complaint_record
  -- RC-VISIT1 (migration 20261231998590): written only by visit_list_add and visit_list_task
  ('visit_lists',
   $$insert into public.visit_lists (id, tenant_id, statement, statement_version, confirmed_by) values (%2$L, %1$L, 'Synthetic statement', 'v1', %5$L)$$,
   'statement_version = statement_version', $$delete from public.visit_lists where id = %2$L$$, false),
  ('visit_list_people',
   $$with v as (insert into public.visit_lists (id, tenant_id, statement, statement_version, confirmed_by) values (gen_random_uuid(), %1$L, 'Synthetic statement', 'v1', %5$L) returning id),
          l as (insert into public.leads (id, tenant_id, company_id, contact_id) values (gen_random_uuid(), %1$L, %3$L, %4$L) returning id, contact_id)
     insert into public.visit_list_people (id, tenant_id, list_id, contact_id, lead_id, visited_on, asked_about) select %2$L, %1$L, v.id, l.contact_id, l.id, date '2026-11-20', 'Synthetic question' from v, l$$,
   'visited_on = visited_on', $$delete from public.visit_list_people where id = %2$L$$, false),
  ('call_complaints',
   $$insert into public.call_complaints (id, tenant_id, kind, noted_by) values (%2$L, %1$L, 'to_business', %5$L)$$,
   'kind = kind', $$delete from public.call_complaints where id = %2$L$$, false),
  ('crm_connections',
   $$insert into public.crm_connections (id, tenant_id, type, events, created_by) values (%2$L, %1$L, 'hubspot', array['lead.created'], %5$L) on conflict (tenant_id, type) do update set updated_at = now()$$,
   'active = active', $$delete from public.crm_connections where id = %2$L$$, true),
  ('crm_deliveries',
   $$with e as (insert into public.crm_connections (tenant_id, type, events, created_by) values (%1$L, 'hubspot', array['lead.created'], %5$L) on conflict (tenant_id, type) do update set updated_at = now() returning id)
     insert into public.crm_deliveries (id, tenant_id, connection_id, event_id, event, subject_kind, subject_id, dedupe_key) select %2$L, %1$L, e.id, gen_random_uuid(), 'lead.created', 'lead', gen_random_uuid(), 'lead.created:' || gen_random_uuid()::text from e$$,
   'status = status', $$delete from public.crm_deliveries where id = %2$L$$, false),
  -- commerce (migration 20261231992340): written only by commerce_* (the Owner's or Admin's for the connection; the scheduler account's for orders and checkouts)
  ('commerce_connections',
   $$insert into public.commerce_connections (id, tenant_id, kind, store_label, token_hash, created_by) values (%2$L, %1$L, 'shopify', 'generic-shop.myshopify.com', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), %5$L) on conflict (tenant_id, kind) do update set updated_at = now()$$,
   'state = state', $$delete from public.commerce_connections where id = %2$L$$, true),
  ('commerce_orders',
   $$with c as (insert into public.commerce_connections (tenant_id, kind, store_label, token_hash, created_by) values (%1$L, 'woocommerce', 'generic-shop.example.com', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), %5$L) on conflict (tenant_id, kind) do update set updated_at = now() returning id)
     insert into public.commerce_orders (id, tenant_id, connection_id, external_id, number) select %2$L, %1$L, c.id, 'o-' || %2$L::text, '#1' from c$$,
   'status = status', $$delete from public.commerce_orders where id = %2$L$$, false),
  ('commerce_checkouts',
   $$with c as (insert into public.commerce_connections (tenant_id, kind, store_label, token_hash, created_by) values (%1$L, 'shopify', 'generic-cart.myshopify.com', encode(sha256(convert_to(%2$L, 'UTF8')), 'hex'), %5$L) on conflict (tenant_id, kind) do update set updated_at = now() returning id)
     insert into public.commerce_checkouts (id, tenant_id, connection_id, external_id, due_at) select %2$L, %1$L, c.id, 'k-' || %2$L::text, now() from c$$,
   'status = status', $$delete from public.commerce_checkouts where id = %2$L$$, false),
  -- notifications out (migration 20261231992345): written only by notify_channel_* (Owner or Admin), the queueing triggers and the worker's notify_delivery_record
  ('notify_channels',
   $$insert into public.notify_channels (id, tenant_id, kind, last4, created_by) values (%2$L, %1$L, 'teams', 'wxyz', %5$L) on conflict (tenant_id, kind) do update set updated_at = now()$$,
   'last4 = last4', $$delete from public.notify_channels where id = %2$L$$, true),
  ('notify_deliveries',
   $$with c as (insert into public.notify_channels (tenant_id, kind, last4, created_by) values (%1$L, 'slack', 'wxyz', %5$L) on conflict (tenant_id, kind) do update set updated_at = now() returning id)
     insert into public.notify_deliveries (id, tenant_id, channel_id, event, subject_kind) select %2$L, %1$L, c.id, 'low_balance', 'balance' from c$$,
   'status = status', $$delete from public.notify_deliveries where id = %2$L$$, false),
  -- a workspace's own switch per helper (migration 20261231170000): written only by agent_switch_set
  ('tenant_agent_switches',
   $$insert into public.tenant_agent_switches (id, tenant_id, agent_name, enabled, updated_by) values (%2$L, %1$L, 'research', false, %5$L) on conflict (tenant_id, agent_name) do update set id = excluded.id$$,
   'enabled = enabled', $$delete from public.tenant_agent_switches where id = %2$L$$, false),
  -- the morning stand-up text (migration 20261231400000): written only by ai_team_standup_save
  ('ai_team_standups',
   $$insert into public.ai_team_standups (id, tenant_id, day, language, body, lines, numbers, draft, by) values (%2$L, %1$L, current_date, 'en', 'Nothing is waiting for you.', '[{"text": "Nothing is waiting for you.", "source": "now.needs_owner"}]'::jsonb, '[]'::jsonb, false, 'schedule') on conflict (tenant_id, day, language) do update set draft = false$$,
   'draft = draft', $$delete from public.ai_team_standups where id = %2$L$$, false),
  ('marks_send_log',
   $$insert into public.marks_send_log (id, tenant_id, batch_id, seq, contact_id, template_id, status, reason, approved_by) values (%2$L, %1$L, %2$L, 1, %4$L, 'marks.en', 'blocked', 'suppressed', %5$L)$$,
   'status = status', $$delete from public.marks_send_log where id = %2$L$$, true),
  -- job CR: the education pack. Written only by definer functions; the modules that guard them (programmes, fees) are OFF for the default pack of the fixture tenants (tests 11 and 12 call
  -- tests.cn_guards_off() first); their own rules are proved in 104 to 107.
  ('institution_profiles',
   $$insert into public.institution_profiles (tenant_id, institution_type, year_start_month, parent_languages, created_by) values (%1$L, 'school', 6, array['en'], %5$L) on conflict (tenant_id) do nothing$$,
   'institution_type = institution_type', $$delete from public.institution_profiles where tenant_id = %1$L$$, false),
  ('programmes',
   $$insert into public.programmes (id, tenant_id, name, kind, group_kind, created_by) values (%2$L, %1$L, 'Generic ' || left(%2$L, 8), 'class', 'section', %5$L)$$,
   'name = name', $$delete from public.programmes where id = %2$L$$, true),
  ('programme_groups',
   $$with p as (insert into public.programmes (id, tenant_id, name, kind, group_kind, created_by) values (%2$L, %1$L, 'Generic ' || left(%2$L, 8), 'class', 'section', %5$L) returning id)
     insert into public.programme_groups (id, tenant_id, programme_id, label, created_by) select %2$L, %1$L, p.id, 'G', %5$L from p$$,
   'label = label', $$delete from public.programme_groups where id = %2$L$$, true),
  ('students',
   $$with p as (insert into public.programmes (id, tenant_id, name, kind, group_kind, created_by) values (%2$L, %1$L, 'Generic ' || left(%2$L, 8), 'class', 'section', %5$L) returning id)
     insert into public.students (id, tenant_id, contact_id, programme_id, child_label, created_by) select %2$L, %1$L, %4$L, p.id, 'Generic', %5$L from p$$,
   'status = status', $$delete from public.students where id = %2$L$$, true),
  ('admissions',
   $$insert into public.admissions (id, tenant_id, lead_id, contact_id, source, created_by) select %2$L, %1$L, (select l.id from public.leads l where l.tenant_id = %1$L order by l.id limit 1), %4$L, 'other', %5$L$$,
   'stage = stage', $$delete from public.admissions where id = %2$L$$, true),
  ('admission_events',
   $$with a as (insert into public.admissions (id, tenant_id, lead_id, contact_id, source, created_by) select %2$L, %1$L, (select l.id from public.leads l where l.tenant_id = %1$L order by l.id limit 1), %4$L, 'other', %5$L returning id)
     insert into public.admission_events (id, tenant_id, admission_id, stage) select %2$L, %1$L, a.id, 'enquiry' from a$$,
   'stage = stage', $$delete from public.admission_events where id = %2$L$$, true),
  ('fee_plans',
   $$with p as (insert into public.programmes (id, tenant_id, name, kind, group_kind, created_by) values (%2$L, %1$L, 'Generic ' || left(%2$L, 8), 'class', 'section', %5$L) returning id)
     insert into public.fee_plans (id, tenant_id, name, programme_id, academic_year, created_by) select %2$L, %1$L, 'Generic ' || left(%2$L, 8), p.id, '2026-27', %5$L from p$$,
   'name = name', $$delete from public.fee_plans where id = %2$L$$, true),
  ('fee_plan_lines',
   $$with p as (insert into public.programmes (id, tenant_id, name, kind, group_kind, created_by) values (%2$L, %1$L, 'Generic ' || left(%2$L, 8), 'class', 'section', %5$L) returning id),
          fp as (insert into public.fee_plans (id, tenant_id, name, programme_id, academic_year, created_by) select %2$L, %1$L, 'Generic ' || left(%2$L, 8), p.id, '2026-27', %5$L from p returning id),
          g as (select set_config('app.fee_plan_edit', %2$L, true))
     insert into public.fee_plan_lines (id, tenant_id, plan_id, head, instalment_no, due_date, amount_paise) select %2$L, %1$L, fp.id, 'tuition', 1, date '2026-10-31', 1000 from fp, g$$,
   'head = head', $$delete from public.fee_plan_lines where id = %2$L$$, true),
  ('fee_assignments',
   $$with p as (insert into public.programmes (id, tenant_id, name, kind, group_kind, created_by) values (%2$L, %1$L, 'Generic ' || left(%2$L, 8), 'class', 'section', %5$L) returning id),
          s as (insert into public.students (id, tenant_id, contact_id, programme_id, child_label, created_by) select %2$L, %1$L, %4$L, p.id, 'Generic', %5$L from p returning id),
          fp as (insert into public.fee_plans (id, tenant_id, name, programme_id, academic_year, created_by) select %2$L, %1$L, 'Generic ' || left(%2$L, 8), (select id from p), '2026-27', %5$L returning id)
     insert into public.fee_assignments (id, tenant_id, student_id, plan_id, academic_year, assigned_on, assigned_by) select %2$L, %1$L, s.id, fp.id, '2026-27', date '2026-10-01', %5$L from s, fp$$,
   'academic_year = academic_year', $$delete from public.fee_assignments where id = %2$L$$, true),
  -- job CV: voice notes. Written only by definer functions; the module that guards them (voice_notes) is OFF for the default pack of the fixture tenants (tests 11 and 12 call tests.cn_guards_off() first).
  ('voice_settings',
   $$insert into public.voice_settings (tenant_id) values (%1$L) on conflict (tenant_id) do nothing$$,
   'speed = speed', $$delete from public.voice_settings where tenant_id = %1$L$$, false),
  ('voice_choices',
   $$insert into public.voice_choices (tenant_id, language, voice_code) values (%1$L, 'en', 'fake-en') on conflict do nothing$$,
   'voice_code = voice_code', $$delete from public.voice_choices where tenant_id = %1$L$$, false),
  ('campaign_voice',
   $$with cmp as (insert into public.campaigns (id, tenant_id, name, kind, language, message_text, steps, created_by) values (%2$L, %1$L, 'Generic campaign', 'payment_due', 'en', 'Payment of {{amount}} is due on {{due_date}}', '[{"offset_days": 0, "time": "10:00"}]'::jsonb, %5$L) returning id)
     insert into public.campaign_voice (id, tenant_id, campaign_id) select %2$L, %1$L, cmp.id from cmp$$,
   'enabled = enabled', $$delete from public.campaign_voice where id = %2$L$$, false),
  ('voice_note_usage',
   $$insert into public.voice_note_usage (tenant_id, ref_id, kind, seconds, chars, voice_code, language) values (%1$L, %2$L, 'note', 5, 50, 'fake-en', 'en')$$,
   'seconds = seconds', $$delete from public.voice_note_usage where ref_id = %2$L$$, false),
  -- calls charged to the wallet (25 Nov 2026): 'pricing.debts' (a tenant table outside the public schema: no client role has any privilege on it, only the public.pricing_* functions touch it).
  -- credits top-up (24 Nov 2026): 'pricing.refunds' (a tenant table outside the public schema: no client role has any privilege on it, only the public.pricing_* functions touch it).
  -- daily allowance (24 Nov 2026): 'daily_caps.use' (a tenant table outside the public schema: no client role has any privilege on it, only public.daily_cap_take touches it).
  -- extra lines, calling compliance and waiting for a line (26 Nov 2026): 'ops.line_caps', 'pricing.extra_lines', 'pricing.number_rent', 'telephony.number_usage_acks', 'telephony.line_waits', 'telephony.line_reserves' (tenant tables outside the public schema: no client role has any privilege on them, only their public.* functions touch them).
  -- business KYC per client (24 Nov 2026): 'telephony.business_clients' (a tenant table outside the public schema: no client role has any privilege on it, only the public.business_client_* functions touch it).
  -- more than one API instance (24 Nov 2026): 'telephony.call_commands' (a tenant table outside the public schema: no client role has any privilege on it, only the public.call_command_* functions touch it).
  -- "Is this a customer?" and "Not a customer" (23 Dec 2026): 'workspace.customer_checks', 'workspace.ignored_numbers' (tenant tables outside the public schema: no client role has any privilege on them, only the public.customer_check_yes / not_a_customer* / ignored_number* functions touch them).
  -- settings for one customer in the chat (27 Dec 2026): 'workspace.customer_chat_settings' (a tenant table outside the public schema: no client role has any privilege on it, only the public.customer_chat_settings_* functions touch it).
  -- campaign audiences are not new leads (30 Dec 2026): 'workspace.enquiry_not_asking' (a tenant table outside the public schema: no client role has any privilege on it, only the intake functions of 20261231998895 write it).
  -- absent batches (31 Dec 2026): 'workspace.absent_batches' (a tenant table outside the public schema: no client role has any privilege on it, only functions of 20261231998898 touch it).
  -- school messages (30 Dec 2026): 'workspace.message_simulations' (a tenant table outside the public schema: no client role has any privilege on it, only functions of 20261231998898 touch it).
  -- number renewal (31 Dec 2026): 'ops.voicelink_own_cost', 'ops.voicelink_renewal_payments', 'ops.voicelink_renewal_items', 'pricing.number_notices' (tables outside the public schema: no client role has any privilege on them, only functions of 20261231998899 and 20261231998901 touch them).
  -- photos customers sent (29 Dec 2026): 'workspace.customer_photos', 'workspace.customer_photo_files' (outside the public schema: no client role has any privilege on them, only functions of 20261231998890 touch them; pgTAP 524).
  -- visits moved or cancelled on a call (27 Dec 2026): 'workspace.visit_change_requests' (outside the public schema: no client role has any privilege on it, only the public.phone_visit_* and public.visit_change_* functions touch it).
  -- the repeat memory of the one save for prices (28 Dec 2026): 'workspace.price_saves' (outside the public schema: no client role has any privilege on it, only public.prices_set touches it).
  -- remember callers (27 Dec 2026): 'workspace.caller_memory_settings' (a tenant table outside the public schema: no client role has any privilege on it, only the public.caller_memory_* functions touch it).
  -- the price of automatic WhatsApp replies (29 Dec 2026): 'pricing.reply_months', 'pricing.auto_replies' (tenant tables outside the public schema: no client role has any privilege on them, only functions of 20261231998875 touch them; pgTAP 522)
  -- photos a caller asked for on a call (25 Dec 2026): 'workspace.call_samples' (a tenant table outside the public schema: no client role has any privilege on it, only functions of 20261231998826 touch it)
  -- GST fields of prices (28 Dec 2026): 'workspace.price_field_saves' (a tenant table outside the public schema: no client role has any privilege on it, only public.price_quote_fields_set touches it).
  -- the assistant calls back who hung up (25 Dec 2026): 'workspace.return_call_settings', 'workspace.return_calls' (tenant tables outside the public schema: no client role has any privilege on them, only the public.return_call_* functions touch them).
  -- sign-up opening (24 Nov 2026): 'signup.trial_identities' (a tenant table outside the public schema: no client role has any privilege on it, only the public.signup_* functions touch it).
  -- billing v2 (13 Nov 2026): 'pricing.subscriptions', 'pricing.wallet_lots', 'pricing.usage', 'pricing.invoices', 'pricing.free_starts', 'pricing.events', 'pricing.orders', 'ops.provider_usage', 'ops.number_purchases', 'ops.outbound_controls' (the platform pause and default daily cap of real outbound calls: one row of switches, no customer data), 'ops.notices' (staff-written notices that may name workspaces by id: no customer data) (tenant tables outside the public schema: no client role has any privilege on them, only the public.pricing_* / public.ops_* functions reach them, proved by pgTAP 193 and 196 and the exempt list of test 93) are classified here by this comment.
  -- billing v2 (13 Nov 2026): 'pricing.subscriptions', 'pricing.wallet_lots', 'pricing.usage', 'pricing.invoices', 'pricing.free_starts', 'pricing.events', 'pricing.orders', 'ops.provider_usage', 'ops.number_purchases', 'admin.number_stock_alerts' (a flag asking to be told when mobile numbers are for sale again: flag and dates, no customer data), 'admin.access_requests' (a support ask: staff reason text, no customer data) (tenant tables outside the public schema: no client role has any privilege on them, only the public.pricing_* / public.ops_* functions reach them, proved by pgTAP 193 and 196 and the exempt list of test 93) are classified here by this comment.
  -- admin console (13 Nov 2026): 'admin.audit', 'admin.access_grants', 'admin.access_approvals', 'admin.tenant_support_settings', 'admin.support_tickets', 'admin.business_notes', 'admin.plan_changes' (tenant tables outside the public schema: no client role has any privilege on them, only the public.admin_* / public.support_access_* functions read and write them; tested in 197_admin_foundation)
  -- job DI: plans and billing. Written only by definer functions (the owner starts a trial and cancels; the channel account records call seconds and applies provider events); read by Owner and Admin.
  ('billing_subscriptions',
   $$insert into public.billing_subscriptions (tenant_id, plan_id, catalogue_version, status, provider, provider_ref, payment_method_on_file, trial_started_at, trial_ends_at) values (%1$L, 'growth', 1, 'trialing', 'fake', 'sub_fake_generic', true, now(), now() + interval '30 days') on conflict (tenant_id) do nothing$$,
   'status = status', $$delete from public.billing_subscriptions where tenant_id = %1$L$$, false),
  ('billing_events',
   $$insert into public.billing_events (tenant_id, event_id, kind, at) values (%1$L, 'ev_' || %2$L, 'trial_started', now())$$,
   'kind = kind', $$delete from public.billing_events where event_id = 'ev_' || %2$L$$, false),
  ('billing_usage_events',
   $$insert into public.billing_usage_events (tenant_id, kind, ref_id, units) values (%1$L, 'call_minutes', %2$L, 60)$$,
   'units = units', $$delete from public.billing_usage_events where ref_id = %2$L$$, false),
  ('billing_topups',
   $$insert into public.billing_topups (tenant_id, id, kind, units) values (%1$L, %2$L, 'call_minutes', 5)$$,
   'units = units', $$delete from public.billing_topups where id = %2$L$$, false),
  ('billing_lapse_reminders',
   $$insert into public.billing_lapse_reminders (tenant_id, day) values (%1$L, 30) on conflict do nothing$$,
   'day = day', $$delete from public.billing_lapse_reminders where tenant_id = %1$L$$, false),
  ('billing_pending_reminders',
   $$insert into public.billing_pending_reminders (tenant_id, day) values (%1$L, 30) on conflict do nothing$$,
   'day = day', $$delete from public.billing_pending_reminders where tenant_id = %1$L$$, false),
  ('billing_trial_reminders',
   $$insert into public.billing_trial_reminders (tenant_id, day) values (%1$L, 11) on conflict do nothing$$,
   'day = day', $$delete from public.billing_trial_reminders where tenant_id = %1$L$$, false),
  ('billing_notices',
   $$insert into public.billing_notices (tenant_id, kind, level, period_start) values (%1$L, 'call_minutes', 80, date '2026-10-01') on conflict do nothing$$,
   'level = level', $$delete from public.billing_notices where tenant_id = %1$L$$, false),
  -- job DS part E2: running out before the month ends (written only by the Owner's / the worker's functions; plans and billing, no module guard)
  ('billing_invoices',
   $$ insert into public.billing_invoices (id, tenant_id, number, kind, description, taxable_paise, gst_rate_bp, total_paise, seller_name, seller_state_code, payment_status) values (%2$L, %1$L, 'S19-2611-' || lpad((('x' || substr(md5(%2$L), 1, 6))::bit(24)::int %% 1000000)::text, 6, '0'), 'topup', 'Generic invoice', 0, 0, 0, 'Generic seller', '36', 'paid_fake') $$,
   'taxable_paise = taxable_paise', $$delete from public.billing_invoices where id = %2$L$$, false),
  ('billing_topup_purchases',
   $$with i as (insert into public.billing_invoices (id, tenant_id, number, kind, description, taxable_paise, gst_rate_bp, total_paise, seller_name, seller_state_code, payment_status) values (%2$L, %1$L, 'S19-2611-' || lpad((('x' || substr(md5(%2$L), 1, 6))::bit(24)::int %% 1000000)::text, 6, '0'), 'topup', 'Generic invoice', 0, 0, 0, 'Generic seller', '36', 'paid_fake') returning id)
     insert into public.billing_topup_purchases (id, tenant_id, pack_code, kind, units, price_paise, invoice_id, source, expires_at) select %2$L, %1$L, 'minutes_100', 'call_minutes', 100, 0, i.id, 'manual', now() + interval '90 days' from i$$,
   'units = units', $$delete from public.billing_topup_purchases where id = %2$L$$, false),
  ('billing_topup_draws',
   $$with i as (insert into public.billing_invoices (id, tenant_id, number, kind, description, taxable_paise, gst_rate_bp, total_paise, seller_name, seller_state_code, payment_status) values (%2$L, %1$L, 'S19-2611-' || lpad((('x' || substr(md5(%2$L), 1, 6))::bit(24)::int %% 1000000)::text, 6, '0'), 'topup', 'Generic invoice', 0, 0, 0, 'Generic seller', '36', 'paid_fake') returning id),
          p as (insert into public.billing_topup_purchases (id, tenant_id, pack_code, kind, units, price_paise, invoice_id, source, expires_at) select %2$L, %1$L, 'minutes_100', 'call_minutes', 100, 0, i.id, 'manual', now() + interval '90 days' from i returning id)
     insert into public.billing_topup_draws (id, tenant_id, purchase_id, kind, units) select %2$L, %1$L, p.id, 'call_minutes', 60 from p$$,
   'units = units', $$delete from public.billing_topup_draws where id = %2$L$$, false),
  ('billing_topup_settings',
   $$insert into public.billing_topup_settings (tenant_id, updated_by) values (%1$L, %5$L) on conflict (tenant_id) do nothing$$,
   'overage_minutes = overage_minutes', $$delete from public.billing_topup_settings where tenant_id = %1$L$$, false),
  ('billing_alert_sends',
   $$insert into public.billing_alert_sends (tenant_id, kind, level, period_start, channel) values (%1$L, 'call_minutes', 80, date '2026-10-01', 'email') on conflict do nothing$$,
   'level = level', $$delete from public.billing_alert_sends where tenant_id = %1$L$$, false),
  ('customer_credit_limits',
   $$insert into public.customer_credit_limits (id, tenant_id, company_id, limit_paise, set_by) values (%2$L, %1$L, %3$L, 100000, %5$L) on conflict (tenant_id, company_id) do nothing$$,
   'limit_paise = limit_paise', $$delete from public.customer_credit_limits where id = %2$L$$, false),
  ('material_quote_policies',
   $$insert into public.material_quote_policies (id, tenant_id, version_no, effective_from, policy, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.material_quote_policies where tenant_id = %1$L), current_date, '{"default_wastage_bps":500,"round_to_pallet":false,"bill_wastage":true,"transport":{"kind":"none"},"advance_bps":5000,"credit_days":0,"validity_days":7,"rounding_mode":"half_up"}'::jsonb, repeat('5', 64))$$,
   'version_no = version_no', $$delete from public.material_quote_policies where id = %2$L$$, false),
  ('material_quotes',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          mp as (insert into public.material_quote_policies (id, tenant_id, version_no, effective_from, policy, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.material_quote_policies where tenant_id = %1$L), current_date, '{"default_wastage_bps":500,"round_to_pallet":false,"bill_wastage":true,"transport":{"kind":"none"},"advance_bps":5000,"credit_days":0,"validity_days":7,"rounding_mode":"half_up"}'::jsonb, repeat('5', 64)) returning id),
          mq as (insert into public.material_quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, policy_version_id, engine_version, request_text, result_text, canonical_hash, as_of, valid_until, trips, material_paise, transport_paise, handling_paise, laying_paise, tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.material_quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', mp.id, '1.0.0', '{}', '{}', repeat('6', 64), current_date, current_date, 1, 0, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, mp returning id)
     select 1 from mq$$,
   'status = status', $$delete from public.material_quotes where id = %2$L$$, true),
  ('material_quote_lines',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          mp as (insert into public.material_quote_policies (id, tenant_id, version_no, effective_from, policy, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.material_quote_policies where tenant_id = %1$L), current_date, '{"default_wastage_bps":500,"round_to_pallet":false,"bill_wastage":true,"transport":{"kind":"none"},"advance_bps":5000,"credit_days":0,"validity_days":7,"rounding_mode":"half_up"}'::jsonb, repeat('5', 64)) returning id),
          mq as (insert into public.material_quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, policy_version_id, engine_version, request_text, result_text, canonical_hash, as_of, valid_until, trips, material_paise, transport_paise, handling_paise, laying_paise, tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.material_quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', mp.id, '1.0.0', '{}', '{}', repeat('6', 64), current_date, current_date, 1, 0, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, mp returning id),
          ci as (insert into public.catalogue_items (id, tenant_id, name, item_kind, sell_unit, area_unit, created_by) values (%2$L, %1$L, 'Generic material', 'material', 'sq_ft', 'sq_ft', %5$L) returning id),
          ql as (insert into public.material_quote_lines (id, tenant_id, quote_id, line_no, catalogue_item_id, name, mode, sold_per, unit_price_paise, gst_bps, billed_quantity, material_paise, tax_paise)
                select %2$L, %1$L, mq.id, 1, ci.id, 'Generic material', 'direct', 'bag', 0, 0, 0, 0, 0 from mq, ci returning id)
     select 1 from ql$$,
   'name = name', $$delete from public.material_quote_lines where id = %2$L$$, false),
  ('delivery_trips',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          mp as (insert into public.material_quote_policies (id, tenant_id, version_no, effective_from, policy, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.material_quote_policies where tenant_id = %1$L), current_date, '{"default_wastage_bps":500,"round_to_pallet":false,"bill_wastage":true,"transport":{"kind":"none"},"advance_bps":5000,"credit_days":0,"validity_days":7,"rounding_mode":"half_up"}'::jsonb, repeat('5', 64)) returning id),
          mq as (insert into public.material_quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, policy_version_id, engine_version, request_text, result_text, canonical_hash, as_of, valid_until, trips, material_paise, transport_paise, handling_paise, laying_paise, tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.material_quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', mp.id, '1.0.0', '{}', '{}', repeat('6', 64), current_date, current_date, 1, 0, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, mp returning id),
          op as (insert into public.order_policy_versions (id, tenant_id, version_no, effective_from, advance_required, dispatch_requires_advance, cancel_allowed_until_state, allow_zero_value_orders, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.order_policy_versions where tenant_id = %1$L), current_date, true, true, 'in_preparation', false, repeat('4', 64)) returning id),
          o as (insert into public.orders (id, tenant_id, order_no, quote_id, material_quote_id, enquiry_id, requirement_id, lead_id, order_total_paise, advance_paise, valid_until, policy_version_id)
                select %2$L, %1$L, (select coalesce(max(order_no), 0) + 1 from public.orders where tenant_id = %1$L), null, mq.id, e.id, r.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 0, 0, current_date, op.id from mq, e, r, op returning id),
          t as (insert into public.delivery_trips (id, tenant_id, order_id, trip_no, challan_no, planned_date, created_by)
                select %2$L, %1$L, o.id, 1, (select coalesce(max(challan_no), 0) + 1 from public.delivery_trips where tenant_id = %1$L), current_date, %5$L from o returning id)
     select 1 from t$$,
   'status = status', $$delete from public.delivery_trips where id = %2$L$$, true),
  ('delivery_trip_lines',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          mp as (insert into public.material_quote_policies (id, tenant_id, version_no, effective_from, policy, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.material_quote_policies where tenant_id = %1$L), current_date, '{"default_wastage_bps":500,"round_to_pallet":false,"bill_wastage":true,"transport":{"kind":"none"},"advance_bps":5000,"credit_days":0,"validity_days":7,"rounding_mode":"half_up"}'::jsonb, repeat('5', 64)) returning id),
          mq as (insert into public.material_quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, policy_version_id, engine_version, request_text, result_text, canonical_hash, as_of, valid_until, trips, material_paise, transport_paise, handling_paise, laying_paise, tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.material_quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', mp.id, '1.0.0', '{}', '{}', repeat('6', 64), current_date, current_date, 1, 0, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, mp returning id),
          ci as (insert into public.catalogue_items (id, tenant_id, name, item_kind, sell_unit, area_unit, created_by) values (%2$L, %1$L, 'Generic material', 'material', 'sq_ft', 'sq_ft', %5$L) returning id),
          ql as (insert into public.material_quote_lines (id, tenant_id, quote_id, line_no, catalogue_item_id, name, mode, sold_per, unit_price_paise, gst_bps, billed_quantity, material_paise, tax_paise)
                select %2$L, %1$L, mq.id, 1, ci.id, 'Generic material', 'direct', 'bag', 0, 0, 0, 0, 0 from mq, ci returning id),
          op as (insert into public.order_policy_versions (id, tenant_id, version_no, effective_from, advance_required, dispatch_requires_advance, cancel_allowed_until_state, allow_zero_value_orders, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.order_policy_versions where tenant_id = %1$L), current_date, true, true, 'in_preparation', false, repeat('4', 64)) returning id),
          o as (insert into public.orders (id, tenant_id, order_no, quote_id, material_quote_id, enquiry_id, requirement_id, lead_id, order_total_paise, advance_paise, valid_until, policy_version_id)
                select %2$L, %1$L, (select coalesce(max(order_no), 0) + 1 from public.orders where tenant_id = %1$L), null, mq.id, e.id, r.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 0, 0, current_date, op.id from mq, e, r, op returning id),
          t as (insert into public.delivery_trips (id, tenant_id, order_id, trip_no, challan_no, planned_date, created_by)
                select %2$L, %1$L, o.id, 1, (select coalesce(max(challan_no), 0) + 1 from public.delivery_trips where tenant_id = %1$L), current_date, %5$L from o returning id)
     insert into public.delivery_trip_lines (id, tenant_id, trip_id, quote_line_id, quantity) select %2$L, %1$L, t.id, ql.id, 1 from t, ql$$,
   'quantity = quantity', $$delete from public.delivery_trip_lines where id = %2$L$$, false),
  ('delivery_trip_events',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          mp as (insert into public.material_quote_policies (id, tenant_id, version_no, effective_from, policy, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.material_quote_policies where tenant_id = %1$L), current_date, '{"default_wastage_bps":500,"round_to_pallet":false,"bill_wastage":true,"transport":{"kind":"none"},"advance_bps":5000,"credit_days":0,"validity_days":7,"rounding_mode":"half_up"}'::jsonb, repeat('5', 64)) returning id),
          mq as (insert into public.material_quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, policy_version_id, engine_version, request_text, result_text, canonical_hash, as_of, valid_until, trips, material_paise, transport_paise, handling_paise, laying_paise, tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.material_quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', mp.id, '1.0.0', '{}', '{}', repeat('6', 64), current_date, current_date, 1, 0, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, mp returning id),
          op as (insert into public.order_policy_versions (id, tenant_id, version_no, effective_from, advance_required, dispatch_requires_advance, cancel_allowed_until_state, allow_zero_value_orders, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.order_policy_versions where tenant_id = %1$L), current_date, true, true, 'in_preparation', false, repeat('4', 64)) returning id),
          o as (insert into public.orders (id, tenant_id, order_no, quote_id, material_quote_id, enquiry_id, requirement_id, lead_id, order_total_paise, advance_paise, valid_until, policy_version_id)
                select %2$L, %1$L, (select coalesce(max(order_no), 0) + 1 from public.orders where tenant_id = %1$L), null, mq.id, e.id, r.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 0, 0, current_date, op.id from mq, e, r, op returning id),
          t as (insert into public.delivery_trips (id, tenant_id, order_id, trip_no, challan_no, planned_date, created_by)
                select %2$L, %1$L, o.id, 1, (select coalesce(max(challan_no), 0) + 1 from public.delivery_trips where tenant_id = %1$L), current_date, %5$L from o returning id)
     insert into public.delivery_trip_events (id, tenant_id, trip_id, seq, to_status) select %2$L, %1$L, t.id, 1, 'planned' from t$$,
   'seq = seq', $$delete from public.delivery_trip_events where id = %2$L$$, false),
  ('delivery_proofs',
   $$with e as (insert into public.enquiries (id, tenant_id, lead_id, channel, received_at, body) values (%2$L, %1$L, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'email', now() - interval '1 hour', 'Need 20 kanjivaram sarees') returning id),
          r as (insert into public.requirements (id, tenant_id, enquiry_id) select %2$L, %1$L, e.id from e returning id),
          mp as (insert into public.material_quote_policies (id, tenant_id, version_no, effective_from, policy, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.material_quote_policies where tenant_id = %1$L), current_date, '{"default_wastage_bps":500,"round_to_pallet":false,"bill_wastage":true,"transport":{"kind":"none"},"advance_bps":5000,"credit_days":0,"validity_days":7,"rounding_mode":"half_up"}'::jsonb, repeat('5', 64)) returning id),
          mq as (insert into public.material_quotes (id, tenant_id, quote_no, requirement_id, enquiry_id, lead_id, status, policy_version_id, engine_version, request_text, result_text, canonical_hash, as_of, valid_until, trips, material_paise, transport_paise, handling_paise, laying_paise, tax_paise, total_paise, advance_paise, balance_paise, needs_owner_approval, rejected_by, rejected_at, reject_code)
                select %2$L, %1$L, (select coalesce(max(quote_no), 0) + 1 from public.material_quotes where tenant_id = %1$L), r.id, e.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 'rejected', mp.id, '1.0.0', '{}', '{}', repeat('6', 64), current_date, current_date, 1, 0, 0, 0, 0, 0, 0, 0, 0, false, %5$L, now(), 'other' from e, r, mp returning id),
          op as (insert into public.order_policy_versions (id, tenant_id, version_no, effective_from, advance_required, dispatch_requires_advance, cancel_allowed_until_state, allow_zero_value_orders, content_sha256) values (%2$L, %1$L, (select coalesce(max(version_no), 0) + 1 from public.order_policy_versions where tenant_id = %1$L), current_date, true, true, 'in_preparation', false, repeat('4', 64)) returning id),
          o as (insert into public.orders (id, tenant_id, order_no, quote_id, material_quote_id, enquiry_id, requirement_id, lead_id, order_total_paise, advance_paise, valid_until, policy_version_id)
                select %2$L, %1$L, (select coalesce(max(order_no), 0) + 1 from public.orders where tenant_id = %1$L), null, mq.id, e.id, r.id, (select id from public.leads where tenant_id = %1$L order by id limit 1), 0, 0, current_date, op.id from mq, e, r, op returning id),
          t as (insert into public.delivery_trips (id, tenant_id, order_id, trip_no, challan_no, planned_date, created_by)
                select %2$L, %1$L, o.id, 1, (select coalesce(max(challan_no), 0) + 1 from public.delivery_trips where tenant_id = %1$L), current_date, %5$L from o returning id)
     insert into public.delivery_proofs (id, trip_id, tenant_id, received_by, photo_id, bucket, path, width, height, bytes, recorded_by) select %2$L, t.id, %1$L, 'Generic receiver', %2$L, app.pod_bucket(%1$L), t.id::text || '/' || %2$L::text || '.jpg', 640, 640, 1000, %5$L from t$$,
   'received_by = received_by', $$delete from public.delivery_proofs where id = %2$L$$, false);

insert into tests.role_matrix (table_name, role, can_select, can_insert, can_update, can_delete)
select t, r, s, i, u, d from (values
  -- Sales create/update; Viewer read-only; Admin/Owner the same plus archive (a column-level rule, tested in 13)
  ('companies',     'owner',  true, true,  true,  false), ('companies',     'admin',  true, true,  true,  false),
  ('companies',     'sales',  true, true,  true,  false), ('companies',     'viewer', true, false, false, false),
  ('contacts',      'owner',  true, true,  true,  false), ('contacts',      'admin',  true, true,  true,  false),
  ('contacts',      'sales',  true, true,  true,  false), ('contacts',      'viewer', true, false, false, false),
  ('leads',         'owner',  true, true,  true,  false), ('leads',         'admin',  true, true,  true,  false),
  ('leads',         'sales',  true, true,  true,  false), ('leads',         'viewer', true, false, false, false),
  ('opportunities', 'owner',  true, true,  true,  false), ('opportunities', 'admin',  true, true,  true,  false),
  ('opportunities', 'sales',  true, true,  true,  false), ('opportunities', 'viewer', true, false, false, false),
  -- Products: only Admin/Owner write
  ('products',      'owner',  true, true,  true,  false), ('products',      'admin',  true, true,  true,  false),
  ('products',      'sales',  true, false, false, false), ('products',      'viewer', true, false, false, false),
  -- Consent ledger: everyone reads; nobody writes directly (the SECURITY DEFINER functions do)
  ('consent_events','owner',  true, false, false, false), ('consent_events','admin',  true, false, false, false),
  ('consent_events','sales',  true, false, false, false), ('consent_events','viewer', true, false, false, false),
  -- T004 evidence model: everyone reads; Owner/Admin/Sales write; nobody deletes. (Archive is Admin+: a
  -- column-level rule tested in 19.) Content columns are not updatable by anybody (tested in 19).
  ('evidence',      'owner',  true, true,  true,  false), ('evidence',      'admin',  true, true,  true,  false),
  ('evidence',      'sales',  true, true,  true,  false), ('evidence',      'viewer', true, false, false, false),
  ('evidence_links','owner',  true, true,  true,  false), ('evidence_links','admin',  true, true,  true,  false),
  ('evidence_links','sales',  true, true,  true,  false), ('evidence_links','viewer', true, false, false, false),
  ('claims',        'owner',  true, true,  true,  false), ('claims',        'admin',  true, true,  true,  false),
  ('claims',        'sales',  true, true,  true,  false), ('claims',        'viewer', true, false, false, false),
  -- T005: everyone reads (data_exports: Owner / Admin only); ICP versions and exports are written by Owner / Admin,
  -- labels by Owner / Admin / Sales; import_batches / import_rows are written ONLY by the definer function.
  ('icp_config_versions','owner',  true, true,  false, false), ('icp_config_versions','admin',  true, true,  false, false),
  ('icp_config_versions','sales',  true, false, false, false), ('icp_config_versions','viewer', true, false, false, false),
  ('lead_labels',   'owner',  true, true,  false, false), ('lead_labels',   'admin',  true, true,  false, false),
  ('lead_labels',   'sales',  true, true,  false, false), ('lead_labels',   'viewer', true, false, false, false),
  ('data_exports',  'owner',  true, true,  false, false), ('data_exports',  'admin',  true, true,  false, false),
  ('data_exports',  'sales',  false, false, false, false), ('data_exports', 'viewer', false, false, false, false),
  ('import_batches','owner',  true, false, false, false), ('import_batches','admin',  true, false, false, false),
  ('import_batches','sales',  true, false, false, false), ('import_batches','viewer', true, false, false, false),
  ('import_rows',   'owner',  true, false, false, false), ('import_rows',   'admin',  true, false, false, false),
  ('import_rows',   'sales',  true, false, false, false), ('import_rows',   'viewer', true, false, false, false),
  -- T006: nobody writes directly. tenant_agent_settings and claim_reviews are readable by every member; agent_runs and
  -- agent_run_steps by Owner / Admin for every row (Sales and Viewer see only the runs they started: tested in 30).
  ('tenant_agent_settings','owner',  true, false, false, false), ('tenant_agent_settings','admin',  true, false, false, false),
  ('tenant_agent_settings','sales',  true, false, false, false), ('tenant_agent_settings','viewer', true, false, false, false),
  ('agent_runs',    'owner',  true, false, false, false), ('agent_runs',    'admin',  true, false, false, false),
  ('agent_runs',    'sales',  false, false, false, false), ('agent_runs',   'viewer', false, false, false, false),
  ('agent_run_steps','owner', true, false, false, false), ('agent_run_steps','admin', true, false, false, false),
  ('agent_run_steps','sales', false, false, false, false), ('agent_run_steps','viewer', false, false, false, false),
  ('agent_cost_reservations','owner', true, false, false, false), ('agent_cost_reservations','admin', true, false, false, false),
  ('agent_cost_reservations','sales', false, false, false, false), ('agent_cost_reservations','viewer', false, false, false, false),
  -- T006b M1: the erasure log is read by Owner / Admin only and written by nobody directly.
  ('erasure_requests','owner', true, false, false, false), ('erasure_requests','admin', true, false, false, false),
  ('erasure_requests','sales', false, false, false, false), ('erasure_requests','viewer', false, false, false, false),
  -- T006b M2: every member reads the gate (the web shows "synthetic data only" while it is closed); nobody writes it from a request.
  ('tenant_data_policy','owner', true, false, false, false), ('tenant_data_policy','admin', true, false, false, false),
  ('tenant_data_policy','sales', true, false, false, false), ('tenant_data_policy','viewer', true, false, false, false),
  ('claim_reviews', 'owner',  true, false, false, false), ('claim_reviews', 'admin',  true, false, false, false),
  ('claim_reviews', 'sales',  true, false, false, false), ('claim_reviews', 'viewer', true, false, false, false),
  -- T008: everyone reads; Owner / Admin / Sales capture an enquiry (and Owner / Admin archive it); requirements and fields are written only by definer functions.
  ('enquiries',     'owner',  true, true,  true,  false), ('enquiries',     'admin',  true, true,  true,  false),
  ('enquiries',     'sales',  true, true,  true,  false), ('enquiries',     'viewer', true, false, false, false),
  ('requirements',  'owner',  true, false, false, false), ('requirements',  'admin',  true, false, false, false),
  ('requirements',  'sales',  true, false, false, false), ('requirements',  'viewer', true, false, false, false),
  ('requirement_fields','owner', true, false, false, false), ('requirement_fields','admin', true, false, false, false),
  ('requirement_fields','sales', true, false, false, false), ('requirement_fields','viewer', true, false, false, false),
  -- T009 part 1: Owner / Admin / Sales read; a Viewer reads none of the prices, policies or mapper config; nobody writes directly.
  ('price_lists',          'owner', true, false, false, false), ('price_lists',          'admin', true, false, false, false),
  ('price_lists',          'sales', true, false, false, false), ('price_lists',          'viewer', false, false, false, false),
  ('price_list_versions',  'owner', true, false, false, false), ('price_list_versions',  'admin', true, false, false, false),
  ('price_list_versions',  'sales', true, false, false, false), ('price_list_versions',  'viewer', false, false, false, false),
  ('price_list_items',     'owner', true, false, false, false), ('price_list_items',     'admin', true, false, false, false),
  ('price_list_items',     'sales', true, false, false, false), ('price_list_items',     'viewer', false, false, false, false),
  ('price_list_breaks',    'owner', true, false, false, false), ('price_list_breaks',    'admin', true, false, false, false),
  ('price_list_breaks',    'sales', true, false, false, false), ('price_list_breaks',    'viewer', false, false, false, false),
  ('quote_policy_versions','owner', true, false, false, false), ('quote_policy_versions','admin', true, false, false, false),
  ('quote_policy_versions','sales', true, false, false, false), ('quote_policy_versions','viewer', false, false, false, false),
  ('mapper_config_versions','owner', true, false, false, false), ('mapper_config_versions','admin', true, false, false, false),
  ('mapper_config_versions','sales', true, false, false, false), ('mapper_config_versions','viewer', false, false, false, false),
  ('item_types',          'owner', true, false, false, false), ('item_types',          'admin', true, false, false, false),
  ('item_types',          'sales', true, false, false, false), ('item_types',          'viewer', false, false, false, false),
  -- T009 part 2: Owner / Admin / Sales read picks, quotes and lines; a Viewer reads no price and no total; nobody writes directly.
  ('requirement_line_picks','owner', true, false, false, false), ('requirement_line_picks','admin', true, false, false, false),
  ('requirement_line_picks','sales', true, false, false, false), ('requirement_line_picks','viewer', false, false, false, false),
  ('quotes',               'owner', true, false, false, false), ('quotes',               'admin', true, false, false, false),
  ('quotes',               'sales', true, false, false, false), ('quotes',               'viewer', false, false, false, false),
  ('quote_lines',          'owner', true, false, false, false), ('quote_lines',          'admin', true, false, false, false),
  ('quote_lines',          'sales', true, false, false, false), ('quote_lines',          'viewer', false, false, false, false),
  -- Order conversion: Owner / Admin / Sales read; a Viewer reads no amount; nobody writes directly.
  ('order_policy_versions','owner', true, false, false, false), ('order_policy_versions','admin', true, false, false, false),
  ('order_policy_versions','sales', true, false, false, false), ('order_policy_versions','viewer', false, false, false, false),
  ('orders',               'owner', true, false, false, false), ('orders',               'admin', true, false, false, false),
  ('orders',               'sales', true, false, false, false), ('orders',               'viewer', false, false, false, false),
  ('order_events',         'owner', true, false, false, false), ('order_events',         'admin', true, false, false, false),
  ('order_events',         'sales', true, false, false, false), ('order_events',         'viewer', false, false, false, false),
  -- T010 part 2: Owner / Admin / Sales read; a Viewer reads none of it; nobody writes directly.
  ('followup_policy_versions','owner', true, false, false, false), ('followup_policy_versions','admin', true, false, false, false),
  ('followup_policy_versions','sales', true, false, false, false), ('followup_policy_versions','viewer', false, false, false, false),
  ('lead_touches',         'owner', true, false, false, false), ('lead_touches',         'admin', true, false, false, false),
  ('lead_touches',         'sales', true, false, false, false), ('lead_touches',         'viewer', false, false, false, false),
  ('followup_drafts',      'owner', true, false, false, false), ('followup_drafts',      'admin', true, false, false, false),
  ('followup_drafts',      'sales', true, false, false, false), ('followup_drafts',      'viewer', false, false, false, false),
  ('question_drafts',      'owner', true, false, false, false), ('question_drafts',      'admin', true, false, false, false),
  ('question_drafts',      'sales', true, false, false, false), ('question_drafts',      'viewer', false, false, false, false),
  -- job AG: the Main agent. Private to the person who started the chat; nobody writes directly.
  ('assistant_conversations','owner', false, false, false, false), ('assistant_conversations','admin', false, false, false, false),
  ('assistant_conversations','sales', false, false, false, false), ('assistant_conversations','viewer', false, false, false, false),
  ('assistant_messages',    'owner', false, false, false, false), ('assistant_messages',    'admin', false, false, false, false),
  ('assistant_messages',    'sales', false, false, false, false), ('assistant_messages',    'viewer', false, false, false, false),
  ('assistant_reply_drafts','owner', false, false, false, false), ('assistant_reply_drafts','admin', false, false, false, false),
  ('assistant_reply_drafts','sales', false, false, false, false), ('assistant_reply_drafts','viewer', false, false, false, false),
  -- job AT: the outbox, its settings and call requests. Owner / Admin / Sales read; a Viewer reads none (a message can hold a price); nobody writes directly.
  ('outbox_settings',      'owner', true, false, false, false), ('outbox_settings',      'admin', true, false, false, false),
  ('outbox_settings',      'sales', true, false, false, false), ('outbox_settings',      'viewer', false, false, false, false),
  ('business_profile',     'owner', true, false, false, false), ('business_profile',     'admin', true, false, false, false),
  ('business_profile',     'sales', true, false, false, false), ('business_profile',     'viewer', true, false, false, false),
  -- job CK: every member reads the definitions; the values are read directly by Owner / Admin / Sales (a Viewer reads them through public.custom_values_get, which hides the personal ones); nobody writes directly
  ('custom_field_defs',    'owner', true, false, false, false), ('custom_field_defs',    'admin', true, false, false, false),
  ('custom_field_defs',    'sales', true, false, false, false), ('custom_field_defs',    'viewer', true, false, false, false),
  ('custom_field_values',  'owner', true, false, false, false), ('custom_field_values',  'admin', true, false, false, false),
  ('custom_field_values',  'sales', true, false, false, false), ('custom_field_values',  'viewer', false, false, false, false),
  ('outbox_messages',      'owner', true, false, false, false), ('outbox_messages',      'admin', true, false, false, false),
  ('outbox_messages',      'sales', true, false, false, false), ('outbox_messages',      'viewer', false, false, false, false),
  ('call_requests',        'owner', true, false, false, false), ('call_requests',        'admin', true, false, false, false),
  ('call_requests',        'sales', true, false, false, false), ('call_requests',        'viewer', false, false, false, false),
  -- job AS: store visits and their hours. Every member reads (Today shows who is coming to anyone who may read leads); nobody writes directly.
  ('store_settings',       'owner', true, false, false, false), ('store_settings',       'admin', true, false, false, false),
  ('store_settings',       'sales', true, false, false, false), ('store_settings',       'viewer', true, false, false, false),
  ('phone_kyc',            'owner', true, false, false, false), ('phone_kyc',            'admin', true, false, false, false),
  ('phone_kyc',            'sales', true, false, false, false), ('phone_kyc',            'viewer', true, false, false, false),
  ('booking_offers',       'owner', true, false, false, false), ('booking_offers',       'admin', true, false, false, false),
  ('booking_offers',       'sales', true, false, false, false), ('booking_offers',       'viewer', true, false, false, false),
  ('store_staff',          'owner', true, false, false, false), ('store_staff',          'admin', true, false, false, false),
  ('store_staff',          'sales', true, false, false, false), ('store_staff',          'viewer', true, false, false, false),
  ('store_visits',         'owner', true, false, false, false), ('store_visits',         'admin', true, false, false, false),
  ('store_visits',         'sales', true, false, false, false), ('store_visits',         'viewer', true, false, false, false),
  ('catalogue_items',      'owner', true, false, false, false), ('catalogue_items',      'admin', true, false, false, false),
  ('catalogue_items',      'sales', true, false, false, false), ('catalogue_items',      'viewer', true, false, false, false),
  ('sell_categories',      'owner', true, false, false, false), ('sell_categories',      'admin', true, false, false, false),
  ('sell_categories',      'sales', true, false, false, false), ('sell_categories',      'viewer', true, false, false, false),
  ('sell_entries',         'owner', true, false, false, false), ('sell_entries',         'admin', true, false, false, false),
  ('sell_entries',         'sales', true, false, false, false), ('sell_entries',         'viewer', true, false, false, false),
  ('price_item_links',     'owner', true, false, false, false), ('price_item_links',     'admin', true, false, false, false),
  ('price_item_links',     'sales', true, false, false, false), ('price_item_links',     'viewer', true, false, false, false),
  ('ai_employees', 'owner', true, false, false, false),
  ('ai_employees', 'admin', true, false, false, false),
  ('ai_employees', 'sales', true, false, false, false),
  ('ai_employees', 'viewer', true, false, false, false),
  ('ai_employee_voices', 'owner', true, false, false, false),
  ('ai_employee_voices', 'admin', true, false, false, false),
  ('ai_employee_voices', 'sales', true, false, false, false),
  ('ai_employee_voices', 'viewer', true, false, false, false),
  ('sell_lists', 'owner', true, false, false, false),
  ('sell_lists', 'admin', true, false, false, false),
  ('sell_lists', 'sales', true, false, false, false),
  ('sell_lists', 'viewer', true, false, false, false),
  ('sell_list_columns', 'owner', true, false, false, false),
  ('sell_list_columns', 'admin', true, false, false, false),
  ('sell_list_columns', 'sales', true, false, false, false),
  ('sell_list_columns', 'viewer', true, false, false, false),
  ('sell_list_rows', 'owner', true, false, false, false),
  ('sell_list_rows', 'admin', true, false, false, false),
  ('sell_list_rows', 'sales', true, false, false, false),
  ('sell_list_rows', 'viewer', true, false, false, false),
  ('sell_list_imports', 'owner', true, false, false, false),
  ('sell_list_imports', 'admin', true, false, false, false),
  ('sell_list_imports', 'sales', true, false, false, false),
  ('sell_list_imports', 'viewer', true, false, false, false),
  ('catalogue_photos',     'owner', true, false, false, false), ('catalogue_photos',     'admin', true, false, false, false),
  ('catalogue_photos',     'sales', true, false, false, false), ('catalogue_photos',     'viewer', true, false, false, false),
  ('outbox_events',       'owner', true, false, false, false), ('outbox_events',       'admin', true, false, false, false),
  ('outbox_events',       'sales', true, false, false, false), ('outbox_events',       'viewer', false, false, false, false),
  ('outbox_message_media', 'owner', true, false, false, false), ('outbox_message_media', 'admin', true, false, false, false),
  ('outbox_message_media', 'sales', true, false, false, false), ('outbox_message_media', 'viewer', false, false, false, false),
  ('scheduler_settings',   'owner', true, false, false, false), ('scheduler_settings',   'admin', true, false, false, false),
  ('scheduler_settings',   'sales', false, false, false, false), ('scheduler_settings',   'viewer', false, false, false, false),
  ('visit_reminders',      'owner', true, false, false, false), ('visit_reminders',      'admin', true, false, false, false),
  ('visit_reminders',      'sales', true, false, false, false), ('visit_reminders',      'viewer', false, false, false, false),
  ('scheduler_runs',       'owner', true, false, false, false), ('scheduler_runs',       'admin', true, false, false, false),
  ('scheduler_runs',       'sales', false, false, false, false), ('scheduler_runs',       'viewer', false, false, false, false),
  -- job CN: money and delivery tables are read by Owner / Admin / Sales (a Viewer reads none); the sites are read by every member; nobody writes directly.
  ('customer_sites', 'owner', true, false, false, false), ('customer_sites', 'admin', true, false, false, false),
  ('customer_sites', 'sales', true, false, false, false), ('customer_sites', 'viewer', true, false, false, false),
  ('ledger_accounts', 'owner', true, false, false, false), ('ledger_accounts', 'admin', true, false, false, false),
  ('ledger_accounts', 'sales', true, false, false, false), ('ledger_accounts', 'viewer', false, false, false, false),
  ('ledger_entries', 'owner', true, false, false, false), ('ledger_entries', 'admin', true, false, false, false),
  ('ledger_entries', 'sales', true, false, false, false), ('ledger_entries', 'viewer', false, false, false, false),
  ('assistant_context_versions', 'owner', true, false, false, false), ('assistant_context_versions', 'admin', true, false, false, false),
  ('assistant_context_versions', 'sales', true, false, false, false), ('assistant_context_versions', 'viewer', true, false, false, false),
  ('lead_profiles', 'owner', true, false, false, false), ('lead_profiles', 'admin', true, false, false, false), ('lead_profiles', 'sales', true, false, false, false), ('lead_profiles', 'viewer', false, false, false, false),
  ('lead_inbound_addresses', 'owner', true, false, false, false), ('lead_inbound_addresses', 'admin', true, false, false, false),
  ('lead_inbound_addresses', 'sales', false, false, false, false), ('lead_inbound_addresses', 'viewer', false, false, false, false),
  ('lead_website_forms', 'owner', true, false, false, false), ('lead_website_forms', 'admin', true, false, false, false),
  ('lead_website_forms', 'sales', false, false, false, false), ('lead_website_forms', 'viewer', false, false, false, false),
  ('tasks', 'owner', true, false, false, false), ('tasks', 'admin', true, false, false, false),
  ('tasks', 'sales', true, false, false, false), ('tasks', 'viewer', true, false, false, false),
  ('task_contacts', 'owner', true, false, false, false), ('task_contacts', 'admin', true, false, false, false),
  ('task_contacts', 'sales', true, false, false, false), ('task_contacts', 'viewer', true, false, false, false),
  ('phone_numbers', 'owner', true, false, false, false), ('phone_numbers', 'admin', true, false, false, false),
  ('phone_numbers', 'sales', false, false, false, false), ('phone_numbers', 'viewer', false, false, false, false),
  ('phone_calls', 'owner', true, false, false, false), ('phone_calls', 'admin', true, false, false, false),
  ('phone_calls', 'sales', true, false, false, false), ('phone_calls', 'viewer', false, false, false, false),
  ('call_back_numbers', 'owner', true, false, false, false), ('call_back_numbers', 'admin', true, false, false, false),
  ('call_back_numbers', 'sales', true, false, false, false), ('call_back_numbers', 'viewer', false, false, false, false),
  ('call_text_retention', 'owner', true, false, false, false), ('call_text_retention', 'admin', true, false, false, false),
  ('call_text_retention', 'sales', false, false, false, false), ('call_text_retention', 'viewer', false, false, false, false),
  ('call_hand_over_settings', 'owner', true, false, false, false), ('call_hand_over_settings', 'admin', true, false, false, false),
  ('call_hand_over_settings', 'sales', false, false, false, false), ('call_hand_over_settings', 'viewer', false, false, false, false),
  ('send_on_request_settings', 'owner', true, false, false, false), ('send_on_request_settings', 'admin', true, false, false, false),
  ('send_on_request_settings', 'sales', false, false, false, false), ('send_on_request_settings', 'viewer', false, false, false, false),
  ('send_on_request_log', 'owner', true, false, false, false), ('send_on_request_log', 'admin', true, false, false, false),
  ('employee_call_goals', 'owner', true, false, false, false), ('employee_call_goals', 'admin', true, false, false, false),
  ('employee_call_goals', 'sales', false, false, false, false), ('employee_call_goals', 'viewer', false, false, false, false),
  ('employee_call_people', 'owner', true, false, false, false), ('employee_call_people', 'admin', true, false, false, false),
  ('employee_call_people', 'sales', false, false, false, false), ('employee_call_people', 'viewer', false, false, false, false),
  ('setup_flows', 'owner', true, false, false, false), ('setup_flows', 'admin', true, false, false, false),
  ('setup_flows', 'sales', false, false, false, false), ('setup_flows', 'viewer', false, false, false, false),
  ('send_on_request_log', 'sales', true, false, false, false), ('send_on_request_log', 'viewer', false, false, false, false),
  ('lead_finder_settings', 'owner', true, false, false, false), ('lead_finder_settings', 'admin', true, false, false, false),
  ('lead_finder_settings', 'sales', true, false, false, false), ('lead_finder_settings', 'viewer', false, false, false, false),
  ('prospect_searches', 'owner', true, false, false, false), ('prospect_searches', 'admin', true, false, false, false),
  ('prospect_searches', 'sales', true, false, false, false), ('prospect_searches', 'viewer', false, false, false, false),
  ('prospects', 'owner', true, false, false, false), ('prospects', 'admin', true, false, false, false),
  ('prospects', 'sales', true, false, false, false), ('prospects', 'viewer', false, false, false, false),
  ('assistant_files', 'owner', false, false, false, false), ('assistant_files', 'admin', false, false, false, false),
  ('assistant_files', 'sales', false, false, false, false), ('assistant_files', 'viewer', false, false, false, false),
  ('assistant_work_plans', 'owner', true, false, false, false), ('assistant_work_plans', 'admin', true, false, false, false),
  ('assistant_work_plans', 'sales', false, false, false, false), ('assistant_work_plans', 'viewer', false, false, false, false),
  ('assistant_work_actions', 'owner', true, false, false, false), ('assistant_work_actions', 'admin', true, false, false, false),
  ('assistant_work_actions', 'sales', false, false, false, false), ('assistant_work_actions', 'viewer', false, false, false, false),
  ('workspace_secrets', 'owner', true, false, false, false), ('workspace_secrets', 'admin', true, false, false, false),
  ('workspace_secrets', 'sales', false, false, false, false), ('workspace_secrets', 'viewer', false, false, false, false),
  ('secret_requests', 'owner', true, false, false, false), ('secret_requests', 'admin', false, false, false, false),
  ('secret_requests', 'sales', false, false, false, false), ('secret_requests', 'viewer', false, false, false, false),
  ('calendar_busy', 'owner', true, false, false, false), ('calendar_busy', 'admin', true, false, false, false),
  ('calendar_busy', 'sales', false, false, false, false), ('calendar_busy', 'viewer', false, false, false, false),
  ('talk_training', 'owner', true, false, false, false), ('talk_training', 'admin', true, false, false, false),
  ('talk_training', 'sales', false, false, false, false), ('talk_training', 'viewer', false, false, false, false),
  ('developer_api_keys', 'owner', true, false, false, false), ('developer_api_keys', 'admin', true, false, false, false),
  ('developer_api_keys', 'sales', false, false, false, false), ('developer_api_keys', 'viewer', false, false, false, false),
  ('commerce_connections', 'owner', true, false, false, false), ('commerce_connections', 'admin', true, false, false, false),
  ('commerce_connections', 'sales', false, false, false, false), ('commerce_connections', 'viewer', false, false, false, false),
  ('commerce_orders', 'owner', true, false, false, false), ('commerce_orders', 'admin', true, false, false, false),
  ('commerce_orders', 'sales', true, false, false, false), ('commerce_orders', 'viewer', false, false, false, false),
  ('commerce_checkouts', 'owner', true, false, false, false), ('commerce_checkouts', 'admin', true, false, false, false),
  ('commerce_checkouts', 'sales', false, false, false, false), ('commerce_checkouts', 'viewer', false, false, false, false),
  ('developer_sandbox_leads', 'owner', true, false, false, false), ('developer_sandbox_leads', 'admin', true, false, false, false),
  ('developer_sandbox_leads', 'sales', false, false, false, false), ('developer_sandbox_leads', 'viewer', false, false, false, false),
  ('developer_live_access', 'owner', true, false, false, false), ('developer_live_access', 'admin', true, false, false, false),
  ('developer_live_access', 'sales', false, false, false, false), ('developer_live_access', 'viewer', false, false, false, false),
  ('webhook_endpoints', 'owner', true, false, false, false), ('webhook_endpoints', 'admin', true, false, false, false),
  ('webhook_endpoints', 'sales', false, false, false, false), ('webhook_endpoints', 'viewer', false, false, false, false),
  ('webhook_deliveries', 'owner', true, false, false, false), ('webhook_deliveries', 'admin', true, false, false, false),
  ('webhook_deliveries', 'sales', false, false, false, false), ('webhook_deliveries', 'viewer', false, false, false, false),
  ('visit_lists', 'owner', true, false, false, false), ('visit_lists', 'admin', true, false, false, false), ('visit_lists', 'sales', false, false, false, false), ('visit_lists', 'viewer', false, false, false, false),
  ('visit_list_people', 'owner', true, false, false, false), ('visit_list_people', 'admin', true, false, false, false), ('visit_list_people', 'sales', false, false, false, false), ('visit_list_people', 'viewer', false, false, false, false),
  ('call_complaints', 'owner', true, false, false, false), ('call_complaints', 'admin', true, false, false, false),
  ('call_complaints', 'sales', false, false, false, false), ('call_complaints', 'viewer', false, false, false, false),
  ('crm_connections', 'owner', true, false, false, false), ('crm_connections', 'admin', true, false, false, false),
  ('crm_connections', 'sales', false, false, false, false), ('crm_connections', 'viewer', false, false, false, false),
  ('crm_deliveries', 'owner', true, false, false, false), ('crm_deliveries', 'admin', true, false, false, false),
  ('crm_deliveries', 'sales', false, false, false, false), ('crm_deliveries', 'viewer', false, false, false, false),
  ('notify_channels', 'owner', true, false, false, false), ('notify_channels', 'admin', true, false, false, false),
  ('notify_channels', 'sales', false, false, false, false), ('notify_channels', 'viewer', false, false, false, false),
  ('notify_deliveries', 'owner', true, false, false, false), ('notify_deliveries', 'admin', true, false, false, false),
  ('notify_deliveries', 'sales', false, false, false, false), ('notify_deliveries', 'viewer', false, false, false, false),
  ('tenant_agent_switches', 'owner', true, false, false, false), ('tenant_agent_switches', 'admin', true, false, false, false),
  ('tenant_agent_switches', 'sales', false, false, false, false), ('tenant_agent_switches', 'viewer', false, false, false, false),
  ('ai_team_standups', 'owner', true, false, false, false), ('ai_team_standups', 'admin', true, false, false, false),
  ('ai_team_standups', 'sales', false, false, false, false), ('ai_team_standups', 'viewer', false, false, false, false),
  ('lead_intake_created', 'owner', true, false, false, false), ('lead_intake_created', 'admin', true, false, false, false),
  ('lead_intake_created', 'sales', false, false, false, false), ('lead_intake_created', 'viewer', false, false, false, false),
  ('campaigns', 'owner', true, false, false, false), ('campaigns', 'admin', true, false, false, false),
  ('campaigns', 'sales', true, false, false, false), ('campaigns', 'viewer', false, false, false, false),
  ('campaign_recipients', 'owner', true, false, false, false), ('campaign_recipients', 'admin', true, false, false, false),
  ('campaign_recipients', 'sales', true, false, false, false), ('campaign_recipients', 'viewer', false, false, false, false),
  ('campaign_steps', 'owner', true, false, false, false), ('campaign_steps', 'admin', true, false, false, false),
  ('campaign_steps', 'sales', true, false, false, false), ('campaign_steps', 'viewer', false, false, false, false),
  ('call_list_items', 'owner', true, false, false, false), ('call_list_items', 'admin', true, false, false, false),
  ('call_list_items', 'sales', true, false, false, false), ('call_list_items', 'viewer', false, false, false, false),
  ('recurring_reminders', 'owner', true, false, false, false), ('recurring_reminders', 'admin', true, false, false, false),
  ('recurring_reminders', 'sales', true, false, false, false), ('recurring_reminders', 'viewer', false, false, false, false),
  ('lead_playbooks', 'owner', true, false, false, false), ('lead_playbooks', 'admin', true, false, false, false), ('lead_playbooks', 'sales', false, false, false, false), ('lead_playbooks', 'viewer', false, false, false, false),
  ('knowledge_sources', 'owner', true, false, false, false), ('knowledge_sources', 'admin', true, false, false, false), ('knowledge_sources', 'sales', false, false, false, false), ('knowledge_sources', 'viewer', false, false, false, false),
  ('knowledge_facts', 'owner', true, false, false, false), ('knowledge_facts', 'admin', true, false, false, false), ('knowledge_facts', 'sales', false, false, false, false), ('knowledge_facts', 'viewer', false, false, false, false),
  ('lead_sources', 'owner', true, false, false, false), ('lead_sources', 'admin', true, false, false, false), ('lead_sources', 'sales', false, false, false, false), ('lead_sources', 'viewer', false, false, false, false),
  ('lead_source_activity', 'owner', true, false, false, false), ('lead_source_activity', 'admin', true, false, false, false), ('lead_source_activity', 'sales', false, false, false, false), ('lead_source_activity', 'viewer', false, false, false, false),
  ('lead_consents', 'owner', true, false, false, false), ('lead_consents', 'admin', true, false, false, false), ('lead_consents', 'sales', false, false, false, false), ('lead_consents', 'viewer', false, false, false, false),
  ('lead_intakes', 'owner', true, false, false, false), ('lead_intakes', 'admin', true, false, false, false), ('lead_intakes', 'sales', false, false, false, false), ('lead_intakes', 'viewer', false, false, false, false),
  ('lead_source_costs', 'owner', true, false, false, false), ('lead_source_costs', 'admin', true, false, false, false), ('lead_source_costs', 'sales', false, false, false, false), ('lead_source_costs', 'viewer', false, false, false, false),
  ('lead_sheet_links', 'owner', true, false, false, false), ('lead_sheet_links', 'admin', true, false, false, false), ('lead_sheet_links', 'sales', false, false, false, false), ('lead_sheet_links', 'viewer', false, false, false, false),
  ('lead_consent_evidence', 'owner', true, false, false, false), ('lead_consent_evidence', 'admin', true, false, false, false), ('lead_consent_evidence', 'sales', true, false, false, false), ('lead_consent_evidence', 'viewer', false, false, false, false),
  ('lead_unparsed', 'owner', true, false, false, false), ('lead_unparsed', 'admin', true, false, false, false), ('lead_unparsed', 'sales', false, false, false, false), ('lead_unparsed', 'viewer', false, false, false, false),
  ('lead_flags', 'owner', true, false, false, false), ('lead_flags', 'admin', true, false, false, false), ('lead_flags', 'sales', true, false, false, false), ('lead_flags', 'viewer', false, false, false, false),
  ('lead_arrivals', 'owner', true, false, false, false), ('lead_arrivals', 'admin', true, false, false, false), ('lead_arrivals', 'sales', true, false, false, false), ('lead_arrivals', 'viewer', false, false, false, false),
  ('outreach_policy', 'owner', true, false, false, false), ('outreach_policy', 'admin', true, false, false, false),
  ('outreach_policy', 'sales', false, false, false, false), ('outreach_policy', 'viewer', false, false, false, false),
  ('outreach_batches', 'owner', true, false, false, false), ('outreach_batches', 'admin', true, false, false, false),
  ('outreach_batches', 'sales', false, false, false, false), ('outreach_batches', 'viewer', false, false, false, false),
  ('outreach_rules', 'owner', true, false, false, false), ('outreach_rules', 'admin', true, false, false, false),
  ('outreach_rules', 'sales', false, false, false, false), ('outreach_rules', 'viewer', false, false, false, false),
  ('outreach_items', 'owner', true, false, false, false), ('outreach_items', 'admin', true, false, false, false),
  ('outreach_items', 'sales', false, false, false, false), ('outreach_items', 'viewer', false, false, false, false),
  ('outreach_attempts', 'owner', true, false, false, false), ('outreach_attempts', 'admin', true, false, false, false),
  ('outreach_attempts', 'sales', false, false, false, false), ('outreach_attempts', 'viewer', false, false, false, false),
  ('outreach_handoffs', 'owner', true, false, false, false), ('outreach_handoffs', 'admin', true, false, false, false),
  ('outreach_handoffs', 'sales', false, false, false, false), ('outreach_handoffs', 'viewer', false, false, false, false),
  ('outcome_details', 'owner', true, false, false, false), ('outcome_details', 'admin', true, false, false, false),
  ('outcome_details', 'sales', false, false, false, false), ('outcome_details', 'viewer', false, false, false, false),
  ('speaking_styles', 'owner', true, false, false, false), ('speaking_styles', 'admin', true, false, false, false),
  ('speaking_styles', 'sales', false, false, false, false), ('speaking_styles', 'viewer', false, false, false, false),
  ('call_settings', 'owner', true, false, false, false), ('call_settings', 'admin', true, false, false, false),
  ('call_settings', 'sales', false, false, false, false), ('call_settings', 'viewer', false, false, false, false),
  ('call_handover_rules', 'owner', true, false, false, false), ('call_handover_rules', 'admin', true, false, false, false),
  ('call_handover_rules', 'sales', false, false, false, false), ('call_handover_rules', 'viewer', false, false, false, false),
  ('jobs_meta', 'owner', true, false, false, false), ('jobs_meta', 'admin', true, false, false, false),
  ('jobs_meta', 'sales', true, false, false, false), ('jobs_meta', 'viewer', true, false, false, false),
  ('job_plans', 'sales', true, false, false, false), ('job_plans', 'viewer', true, false, false, false),
  ('job_plans', 'owner', true, false, false, false), ('job_plans', 'admin', true, false, false, false),
  ('job_faqs', 'owner', true, false, false, false), ('job_faqs', 'admin', true, false, false, false),
  ('job_faqs', 'sales', true, false, false, false), ('job_faqs', 'viewer', true, false, false, false),
  ('queued_replies', 'owner', true, false, false, false), ('queued_replies', 'admin', true, false, false, false),
  ('queued_replies', 'sales', true, false, false, false), ('queued_replies', 'viewer', false, false, false, false),
  ('price_asks', 'owner', true, false, false, false), ('price_asks', 'admin', true, false, false, false),
  ('price_asks', 'sales', true, false, false, false), ('price_asks', 'viewer', false, false, false, false),
  ('unanswered_questions', 'owner', true, false, false, false), ('unanswered_questions', 'admin', true, false, false, false),
  ('unanswered_questions', 'sales', false, false, false, false), ('unanswered_questions', 'viewer', false, false, false, false),
  ('assistant_settings', 'owner', true, false, false, false), ('assistant_settings', 'admin', true, false, false, false),
  ('assistant_settings', 'sales', false, false, false, false), ('assistant_settings', 'viewer', false, false, false, false),
  ('own_voices', 'owner', true, false, false, false), ('own_voices', 'admin', true, false, false, false),
  ('own_voices', 'sales', false, false, false, false), ('own_voices', 'viewer', false, false, false, false),
  ('outcomes', 'owner', true, false, false, false), ('outcomes', 'admin', true, false, false, false),
  ('outcomes', 'sales', true, false, false, false), ('outcomes', 'viewer', true, false, false, false),
  ('customer_credit_limits', 'owner', true, false, false, false), ('customer_credit_limits', 'admin', true, false, false, false),
  ('customer_credit_limits', 'sales', true, false, false, false), ('customer_credit_limits', 'viewer', false, false, false, false),
  ('material_quote_policies', 'owner', true, false, false, false), ('material_quote_policies', 'admin', true, false, false, false),
  ('material_quote_policies', 'sales', true, false, false, false), ('material_quote_policies', 'viewer', false, false, false, false),
  ('material_quotes', 'owner', true, false, false, false), ('material_quotes', 'admin', true, false, false, false),
  ('material_quotes', 'sales', true, false, false, false), ('material_quotes', 'viewer', false, false, false, false),
  ('material_quote_lines', 'owner', true, false, false, false), ('material_quote_lines', 'admin', true, false, false, false),
  ('material_quote_lines', 'sales', true, false, false, false), ('material_quote_lines', 'viewer', false, false, false, false),
  ('delivery_trips', 'owner', true, false, false, false), ('delivery_trips', 'admin', true, false, false, false),
  ('delivery_trips', 'sales', true, false, false, false), ('delivery_trips', 'viewer', false, false, false, false),
  ('delivery_trip_lines', 'owner', true, false, false, false), ('delivery_trip_lines', 'admin', true, false, false, false),
  ('delivery_trip_lines', 'sales', true, false, false, false), ('delivery_trip_lines', 'viewer', false, false, false, false),
  ('delivery_trip_events', 'owner', true, false, false, false), ('delivery_trip_events', 'admin', true, false, false, false),
  ('delivery_trip_events', 'sales', true, false, false, false), ('delivery_trip_events', 'viewer', false, false, false, false),
  ('delivery_proofs', 'owner', true, false, false, false), ('delivery_proofs', 'admin', true, false, false, false),
  ('delivery_proofs', 'sales', true, false, false, false), ('delivery_proofs', 'viewer', false, false, false, false),
  -- job CR: the programmes and the profile are read by every member; the students, the admissions and the fee tables (children and money) only by Owner / Admin / Sales; nobody writes directly.
  ('institution_profiles', 'owner', true, false, false, false), ('institution_profiles', 'admin', true, false, false, false),
  ('institution_profiles', 'sales', true, false, false, false), ('institution_profiles', 'viewer', true, false, false, false),
  ('marks_send_log', 'owner', true, false, false, false), ('marks_send_log', 'admin', true, false, false, false),
  ('marks_send_log', 'sales', false, false, false, false), ('marks_send_log', 'viewer', false, false, false, false),
  ('programmes', 'owner', true, false, false, false), ('programmes', 'admin', true, false, false, false),
  ('programmes', 'sales', true, false, false, false), ('programmes', 'viewer', true, false, false, false),
  ('programme_groups', 'owner', true, false, false, false), ('programme_groups', 'admin', true, false, false, false),
  ('programme_groups', 'sales', true, false, false, false), ('programme_groups', 'viewer', true, false, false, false),
  ('students', 'owner', true, false, false, false), ('students', 'admin', true, false, false, false),
  ('students', 'sales', true, false, false, false), ('students', 'viewer', false, false, false, false),
  ('admissions', 'owner', true, false, false, false), ('admissions', 'admin', true, false, false, false),
  ('admissions', 'sales', true, false, false, false), ('admissions', 'viewer', false, false, false, false),
  ('admission_events', 'owner', true, false, false, false), ('admission_events', 'admin', true, false, false, false),
  ('admission_events', 'sales', true, false, false, false), ('admission_events', 'viewer', false, false, false, false),
  ('fee_plans', 'owner', true, false, false, false), ('fee_plans', 'admin', true, false, false, false),
  ('fee_plans', 'sales', true, false, false, false), ('fee_plans', 'viewer', false, false, false, false),
  ('fee_plan_lines', 'owner', true, false, false, false), ('fee_plan_lines', 'admin', true, false, false, false),
  ('fee_plan_lines', 'sales', true, false, false, false), ('fee_plan_lines', 'viewer', false, false, false, false),
  ('fee_assignments', 'owner', true, false, false, false), ('fee_assignments', 'admin', true, false, false, false),
  ('fee_assignments', 'sales', true, false, false, false), ('fee_assignments', 'viewer', false, false, false, false),
  -- job CV: the voice settings, choices, campaign switch and ledger are read by Owner and Admin; nobody writes directly.
  ('voice_settings', 'owner', true, false, false, false), ('voice_settings', 'admin', true, false, false, false),
  ('voice_settings', 'sales', false, false, false, false), ('voice_settings', 'viewer', false, false, false, false),
  ('voice_choices', 'owner', true, false, false, false), ('voice_choices', 'admin', true, false, false, false),
  ('voice_choices', 'sales', false, false, false, false), ('voice_choices', 'viewer', false, false, false, false),
  ('campaign_voice', 'owner', true, false, false, false), ('campaign_voice', 'admin', true, false, false, false),
  ('campaign_voice', 'sales', false, false, false, false), ('campaign_voice', 'viewer', false, false, false, false),
  ('voice_note_usage', 'owner', true, false, false, false), ('voice_note_usage', 'admin', true, false, false, false),
  ('voice_note_usage', 'sales', false, false, false, false), ('voice_note_usage', 'viewer', false, false, false, false),
  -- job DI: the billing tables are read by Owner and Admin; nobody writes directly.
  ('billing_subscriptions', 'owner', true, false, false, false), ('billing_subscriptions', 'admin', true, false, false, false),
  ('billing_subscriptions', 'sales', false, false, false, false), ('billing_subscriptions', 'viewer', false, false, false, false),
  ('billing_events', 'owner', true, false, false, false), ('billing_events', 'admin', true, false, false, false),
  ('billing_events', 'sales', false, false, false, false), ('billing_events', 'viewer', false, false, false, false),
  ('billing_usage_events', 'owner', true, false, false, false), ('billing_usage_events', 'admin', true, false, false, false),
  ('billing_usage_events', 'sales', false, false, false, false), ('billing_usage_events', 'viewer', false, false, false, false),
  ('billing_topups', 'owner', true, false, false, false), ('billing_topups', 'admin', true, false, false, false),
  ('billing_topups', 'sales', false, false, false, false), ('billing_topups', 'viewer', false, false, false, false),
  ('billing_lapse_reminders', 'owner', true, false, false, false), ('billing_lapse_reminders', 'admin', true, false, false, false),
  ('billing_lapse_reminders', 'sales', false, false, false, false), ('billing_lapse_reminders', 'viewer', false, false, false, false),
  ('billing_pending_reminders', 'owner', true, false, false, false), ('billing_pending_reminders', 'admin', true, false, false, false),
  ('billing_pending_reminders', 'sales', false, false, false, false), ('billing_pending_reminders', 'viewer', false, false, false, false),
  ('billing_trial_reminders', 'owner', true, false, false, false), ('billing_trial_reminders', 'admin', true, false, false, false),
  ('billing_trial_reminders', 'sales', false, false, false, false), ('billing_trial_reminders', 'viewer', false, false, false, false),
  ('billing_notices', 'owner', true, false, false, false), ('billing_notices', 'admin', true, false, false, false),
  ('billing_notices', 'sales', false, false, false, false), ('billing_notices', 'viewer', false, false, false, false),
  ('billing_invoices', 'owner', true, false, false, false), ('billing_invoices', 'admin', true, false, false, false),
  ('billing_invoices', 'sales', false, false, false, false), ('billing_invoices', 'viewer', false, false, false, false),
  ('billing_topup_purchases', 'owner', true, false, false, false), ('billing_topup_purchases', 'admin', true, false, false, false),
  ('billing_topup_purchases', 'sales', false, false, false, false), ('billing_topup_purchases', 'viewer', false, false, false, false),
  ('billing_topup_draws', 'owner', true, false, false, false), ('billing_topup_draws', 'admin', true, false, false, false),
  ('billing_topup_draws', 'sales', false, false, false, false), ('billing_topup_draws', 'viewer', false, false, false, false),
  ('billing_topup_settings', 'owner', true, false, false, false), ('billing_topup_settings', 'admin', true, false, false, false),
  ('billing_topup_settings', 'sales', false, false, false, false), ('billing_topup_settings', 'viewer', false, false, false, false),
  ('billing_alert_sends', 'owner', true, false, false, false), ('billing_alert_sends', 'admin', true, false, false, false),
  ('billing_alert_sends', 'sales', false, false, false, false), ('billing_alert_sends', 'viewer', false, false, false, false),
  -- T002 tables
  ('memberships',   'owner',  true, true,  true,  true ), ('memberships',   'admin',  true, true,  true,  true ),
  ('memberships',   'sales',  true, false, false, false), ('memberships',   'viewer', true, false, false, false),
  ('audit_events',  'owner',  true, false, false, false), ('audit_events',  'admin',  true, false, false, false),
  ('audit_events',  'sales',  false, false, false, false), ('audit_events', 'viewer', false, false, false, false)
) as m(t, r, s, i, u, d);

select plan(1);
select pass('tenant table registry installed');
select * from finish();
