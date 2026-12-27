-- The two tables of the replies to our visit messages (998848) go with an erasure: workspace.visit_words and workspace.visit_asks. They hold ids and closed words only, but the ids are a person's, and both tables hold the
-- business's own row (references public.tenants, on delete restrict).
--   1. app.erase_tenant deletes the business's rows and counts them ("visit_words.deleted", "visit_asks.deleted"). It does so BEFORE it marks the contacts erased: the trigger of 2 would delete them uncounted.
--   2. An erased person: a trigger on contacts deletes the rows of their messages and conversations, like contacts_chat_settings_forget (998852). Nothing needs them after it: an erased person's messages are never handed over
--      (scheduler_visit_words_pending), and what waited in the outbox is blocked (contacts_block_pending_outbox).
-- WAY BACK (a new migration): drop trigger contacts_visit_words_forget and function app.visit_words_forget(); take the block marked 998853 out of app.erase_tenant again. Deleted rows do not come back and are not needed.

set local lock_timeout = '5s';

create function app.visit_words_forget() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from workspace.visit_asks a
   where a.workspace_id = new.tenant_id and a.lead_id in (select l.id from public.leads l where l.tenant_id = new.tenant_id and l.contact_id = new.id);
  delete from workspace.visit_words w
   where w.workspace_id = new.tenant_id
     and w.enquiry_id in (select e.id from public.enquiries e where e.tenant_id = new.tenant_id
                             and (e.contact_id = new.id or e.lead_id in (select l.id from public.leads l where l.tenant_id = new.tenant_id and l.contact_id = new.id)));
  return null;
end;
$$;
comment on function app.visit_words_forget() is 'An erased person: which of their messages were about a visit, and which visit, is forgotten.';
revoke all on function app.visit_words_forget() from public, anon, authenticated, service_role;
create trigger contacts_visit_words_forget after update of erased_at on public.contacts
  for each row when (old.erased_at is null and new.erased_at is not null) execute function app.visit_words_forget();

do $patch$
declare
  v_def text := pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure);
  v_old constant text := $a$  update public.contacts set erased_at = now(), archived_at = coalesce(archived_at, now())
   where tenant_id = r.tenant_id and erased_at is null;$a$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
    raise exception 'visit words erased: app.erase_tenant is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, $b$  -- 998853: which messages were about a visit (998848); before the contacts, whose trigger deletes them uncounted
  delete from workspace.visit_asks where workspace_id = r.tenant_id;
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'visit_asks.deleted', n);
  delete from workspace.visit_words where workspace_id = r.tenant_id;
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'visit_words.deleted', n);
$b$ || v_old);
end;
$patch$;
