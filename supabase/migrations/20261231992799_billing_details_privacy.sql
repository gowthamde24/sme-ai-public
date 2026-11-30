-- The billing details added to the business profile (migration 20261231992793) are personal data: the audit trail must not hold them by value, and erasing a workspace must wipe them. The issued
-- invoices keep their own stored copy (statutory records, pricing.invoices): erasure does not touch those.

-- the erasure engine names the rows it wipes by `id`
alter table public.business_profile add column id uuid not null default gen_random_uuid();
alter table public.business_profile add constraint business_profile_id_key unique (id);
comment on column public.business_profile.id is 'SAFE: a row id, used by the erasure engine. CLEAN-EXEMPT: uuid';

drop trigger audit_business_profile on public.business_profile;
create trigger audit_business_profile after insert or update or delete on public.business_profile
  for each row execute function app.audit_row_change('business_profile', 'legal_name,billing_address,billing_city,billing_pin');

insert into erasure.registry (table_name, column_name, scope, strategy, replacement) values
  ('business_profile', 'legal_name',      'tenant', 'null',      'erased:1'),
  ('business_profile', 'legal_name',      'sweep',  'substring', 'erased:1'),
  ('business_profile', 'billing_address', 'tenant', 'null',      'erased:1'),
  ('business_profile', 'billing_address', 'sweep',  'substring', 'erased:1'),
  ('business_profile', 'billing_city',    'tenant', 'null',      'erased:1'),
  ('business_profile', 'billing_city',    'sweep',  'substring', 'erased:1'),
  ('business_profile', 'billing_pin',     'tenant', 'null',      'erased:1'),
  ('business_profile', 'billing_pin',     'sweep',  'substring', 'erased:1');

-- these three are checked by app.text_is_clean, so they carry no exemption
comment on column public.business_profile.legal_name is 'PII: the business''s legal name as it should read on an invoice (may be a person''s name). Erased with the workspace.';
comment on column public.business_profile.billing_address is 'PII: the billing address printed on invoices. Erased with the workspace.';
comment on column public.business_profile.billing_city is 'PII: the billing city printed on invoices. Erased with the workspace.';
