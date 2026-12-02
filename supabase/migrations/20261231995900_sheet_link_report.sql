-- An honest report per Google-sheet link (2 Dec 2026; docs/contracts/lead-sources.md). The database kept only the counts of what the sheet's rows became (added, merged, already imported ...); a row the worker could not use
-- (no phone and no e-mail; a phone cell that is an error such as #ERROR!, #N/A) was never sent, so nobody could say "row 7 was skipped, it has no phone number".
--   * a new column `last_report` (numbers, row numbers and closed reason words only: never a cell's text), written only by the worker through the new function `scheduler_lead_sheet_report`;
--   * the link's json gets one more key, `report`: ADDITIVE (an older API ignores a key it does not read; the API of this release strips or models it);
--   * the existing function `scheduler_lead_sheet_apply` is NOT touched (the old worker keeps working; no function is dropped or renamed).
alter table public.lead_sheet_links add column last_report jsonb check (last_report is null or (jsonb_typeof(last_report) = 'object' and pg_column_size(last_report) <= 8000));
comment on column public.lead_sheet_links.last_report is 'SAFE: how many rows the sheet had, the row numbers the worker skipped or kept by e-mail, each with a closed reason word. Never a cell''s text. CLEAN-EXEMPT: not client-writable (written only by the worker''s function)';

create or replace function app.lead_sheet_link_json(l public.lead_sheet_links) returns jsonb
language sql
stable
set search_path = ''
as $$
  select jsonb_build_object(
    'id', l.id, 'status', l.status, 'source', l.source_tag, 'last_synced_at', l.last_synced_at, 'last_row_count', l.last_row_count, 'last_result', l.last_result, 'last_error', l.last_error,
    'created_at', l.created_at, 'next_sync_at', case when l.status = 'active' then coalesce(l.last_synced_at, l.created_at) + interval '15 minutes' end,
    'consent_id', l.consent_id, 'mapping', l.mapping, 'report', l.last_report)
$$;

create function public.scheduler_lead_sheet_report(p_link_id uuid, p_report jsonb) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_n integer;
begin
  if auth.uid() is null or not app.is_scheduler() then
    perform app.lead_error('deny');
  end if;
  if p_link_id is null or p_report is null or jsonb_typeof(p_report) <> 'object' or pg_column_size(p_report) > 8000 then
    perform app.lead_error('invalid');
  end if;
  update public.lead_sheet_links set last_report = p_report, updated_at = app.outbox_now() where id = p_link_id;
  get diagnostics v_n = row_count;
  return v_n = 1;
end;
$$;
revoke all on function public.scheduler_lead_sheet_report(uuid, jsonb) from public, anon;
grant execute on function public.scheduler_lead_sheet_report(uuid, jsonb) to authenticated;

-- How often a sheet is read is now a setting of the API/worker (SHEET_SYNC_EVERY_MIN, 2..60, default 5; the owner asked on 2 Dec 2026 whether 15 minutes was too late). The old one-argument function (15 minutes) stays
-- untouched for the older worker. A link whose last read failed waits four times as long (at most 60 minutes) so a sheet that stays unreachable is not hammered. No default on the new argument: with a default
-- the call with only `p_limit` would match two functions.
create function public.scheduler_sheet_links_due(p_limit integer, p_every_minutes integer) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.lead_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 50 or p_every_minutes is null or p_every_minutes not between 2 and 60 then
    perform app.lead_error('invalid');
  end if;
  return coalesce((
    select jsonb_agg(jsonb_build_object('id', d.id, 'sheet_id', d.sheet_id, 'gid', d.gid, 'mapping', d.mapping, 'header_sha', d.header_sha) order by d.last_synced_at nulls first, d.id)
      from (select * from public.lead_sheet_links l
             where l.status = 'active'
               and (l.last_synced_at is null
                    or l.last_synced_at < app.outbox_now() - make_interval(mins => case when l.last_error is not null then least(60, p_every_minutes * 4) else p_every_minutes end))
             order by l.last_synced_at nulls first, l.id limit p_limit) d), '[]'::jsonb);
end;
$$;
revoke all on function public.scheduler_sheet_links_due(integer, integer) from public, anon;
grant execute on function public.scheduler_sheet_links_due(integer, integer) to authenticated;
