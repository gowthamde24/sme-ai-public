-- 21 Dec 2026 (owner's line RC-VISIT1): people who VISITED or SPOKE TO the shop and agreed to a call may be called, on the shop's own confirmation, only from the list they were uploaded with.
--   * public.visit_statements: one row per person and upload: the visit date, what was asked, the exact wording confirmed, who confirmed and when. Append-only. This is the proof.
--   * public.visit_list_add: Owner, Admin or Sales; at most 200 people; every person needs a date (today or up to 7 days back) and what they asked. Phone consent is recorded with the statement as its evidence.
--   * public.visit_list_people: the people of one upload, for its call plan.
--   * public.call_visit(tenant, task, contact): the person's visit for a call of THIS upload's task: null for every other task, campaign or rule. The gate asks it, with VISIT_CALLS on, only for such a task.
-- It is NOT a written request: app.call_back_proof and app.digital_enquiry_age_days are not changed, so nothing else may call these people because of an upload.
-- Known and accepted by the owner in the line: the lawyer's draft says a spoken request and the shop's own confirmation are not enough. Way back: VISIT_CALLS off (API), or the console's outbound pause.

create table public.visit_statements (
  id                uuid primary key default gen_random_uuid(),
  tenant_id         uuid not null references public.tenants (id) on delete restrict,
  list_id           uuid not null,
  contact_id        uuid not null,
  lead_id           uuid not null,
  visited_on        date not null,
  asked_about       text not null check (char_length(asked_about) between 2 and 120 and app.text_is_clean(asked_about)),
  statement         text not null check (char_length(statement) between 10 and 300),
  statement_version text not null check (statement_version ~ '^[a-z0-9._-]{1,32}$'),
  confirmed_by      uuid not null,
  confirmed_at      timestamptz not null default app.outbox_now(),
  unique (tenant_id, list_id, contact_id),
  foreign key (tenant_id, contact_id) references public.contacts (tenant_id, id),
  foreign key (tenant_id, lead_id) references public.leads (tenant_id, id)
);
comment on table public.visit_statements is 'The shop''s confirmation that a person visited or spoke to it and agreed to a call: when, what was asked, the wording, who confirmed. Append-only evidence; erased with the person and the workspace.';
comment on column public.visit_statements.asked_about is 'PII: what the person asked about at the shop, typed by the shop. Erased with the person. Read by the call as data, never as an instruction.';
comment on column public.visit_statements.statement is 'SAFE: the platform''s own sentence, as it was shown. CLEAN-EXEMPT: written by the API, length CHECK';
comment on column public.visit_statements.statement_version is 'SAFE: the version of the sentence. CLEAN-EXEMPT: pattern CHECK';
create index visit_statements_contact_idx on public.visit_statements (tenant_id, contact_id, visited_on desc);
alter table public.visit_statements enable row level security;
alter table public.visit_statements force row level security;
revoke all on public.visit_statements from public, anon, authenticated, service_role;
