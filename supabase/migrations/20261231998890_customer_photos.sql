-- The photos customers send on WhatsApp, kept so that the shop can see them in the chat (29 Dec 2026; docs/contracts/customer-photos.md). Switch CUSTOMER_PHOTOS (API and worker), off by default: with it off nothing is
-- written here and the chat shows its line as before.
--   1. The webhook writes only Meta's id of the picture (public.wa_customer_photo), after the message itself is stored. The worker fetches the picture, cleans it and stores two JPEGs (1280 px and 320 px).
--   2. workspace.customer_photos: one row per photo message: waiting -> stored -> expired, or waiting -> gone (Meta no longer has it, or it is no photo). An erased person's rows are deleted.
--   3. workspace.customer_photo_files: every pair of files that is, or may be, in storage. A pair is written down BEFORE it is uploaded, to be removed in an hour; "stored" takes that date away; an erasure, the
--      90 days and a failed attempt set it to now (an attempt that failed while uploading keeps its hour: the upload may still finish). The worker removes the files and only then the row, so nothing stays in storage that no row knows, also after a crash.
--   4. One private bucket, `customer-photos`, path `<workspace>/<file id>.jpg` and `<file id>_t.jpg`. A member (Owner, Admin, Sales: who reads the chat) reads a file ONLY while its row says stored: from the moment of an
--      erasure no new address can be signed. Only the worker writes and removes. No service key.
--   5. While "Is this a customer?" is open for a person (a number that is also used for private chats) their pictures are NOT fetched; after "Yes" they are, after "Not a customer" the rows go with the erasure.
--   6. Kept 90 days (app.customer_photo_days). The shortest age an Owner can choose for the words of messages is 90 days, so a picture never outlives the words of its message.
-- WAY BACK: switch CUSTOMER_PHOTOS off; `delete from workspace.customer_photos;` and let the worker empty workspace.customer_photo_files (it does so with the switch off too); then, in a new migration, drop the functions, the
-- trigger on contacts, the policies and the two tables, and take the block marked 998890 out of app.erase_tenant.

set local lock_timeout = '5s';

-- ------------------------------------------------------------------------------------------------------------------------------ tables
create table workspace.customer_photo_files (
  file_id      uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.tenants (id) on delete restrict,
  remove_after timestamptz,
  created_at   timestamptz not null default app.outbox_now()
);
create index customer_photo_files_remove_idx on workspace.customer_photo_files (remove_after) where remove_after is not null;
create index customer_photo_files_workspace_idx on workspace.customer_photo_files (workspace_id, created_at);  -- created_at: the fair share counts a shop's last minute
alter table workspace.customer_photo_files enable row level security;
alter table workspace.customer_photo_files force row level security;
revoke all on workspace.customer_photo_files from public, anon, authenticated, service_role;
comment on table workspace.customer_photo_files is '29 Dec 2026: the files of customers'' photos that are or may be in the bucket customer-photos, and when the worker is to remove them. Ids and times only.';

create table workspace.customer_photos (
  enquiry_id   uuid primary key,
  workspace_id uuid not null references public.tenants (id) on delete restrict,
  state        text not null default 'waiting' check (state in ('waiting', 'stored', 'gone', 'expired')),
  media_id     text check (media_id ~ '^[0-9]{5,40}$'),
  file_id      uuid references workspace.customer_photo_files (file_id),
  width        integer check (width between 1 and 1280),
  height       integer check (height between 1 and 1280),
  attempts     smallint not null default 0 check (attempts between 0 and 20),
  next_try_at  timestamptz not null default app.outbox_now(),
  noted_at     timestamptz not null default app.outbox_now(),
  check ((state = 'waiting') = (media_id is not null)),
  check (state = 'waiting' or (state = 'stored') = (file_id is not null)),
  check ((state = 'stored') = (width is not null and height is not null))
);
create index customer_photos_workspace_idx on workspace.customer_photos (workspace_id);
create index customer_photos_file_idx on workspace.customer_photos (file_id);
create index customer_photos_waiting_idx on workspace.customer_photos (next_try_at) where state = 'waiting';
create index customer_photos_stored_idx on workspace.customer_photos (noted_at) where state = 'stored';
alter table workspace.customer_photos enable row level security;
alter table workspace.customer_photos force row level security;
revoke all on workspace.customer_photos from public, anon, authenticated, service_role;
comment on table workspace.customer_photos is '29 Dec 2026: the photos customers sent on WhatsApp, one row per message. The picture is in the private bucket customer-photos; here are ids, a closed word and the size.';
comment on column workspace.customer_photos.state is 'SAFE: a closed word. CLEAN-EXEMPT: closed CHECK list';
comment on column workspace.customer_photos.media_id is 'SAFE: Meta''s number of the picture, only until it is fetched. CLEAN-EXEMPT: digits only (CHECK)';

create function app.customer_photo_days() returns integer
language sql
immutable
set search_path = ''
as $$ select 90 $$;
comment on function app.customer_photo_days() is 'How long a customer''s photo is kept, in days.';
revoke all on function app.customer_photo_days() from public, anon, authenticated, service_role;

-- is "Is this a customer?" still open for the person who sent this message?
create function app.customer_photo_asks(p_tenant uuid, p_enquiry uuid) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (select 1 from public.enquiries e
                   join public.leads l on l.tenant_id = e.tenant_id and l.id = e.lead_id
                   join workspace.customer_checks c on c.tenant_id = l.tenant_id and c.contact_id = l.contact_id and c.state = 'ask'
                  where e.tenant_id = p_tenant and e.id = p_enquiry)
$$;
comment on function app.customer_photo_asks(uuid, uuid) is 'Nobody has said yet that this person is a customer: the picture may be private and is not fetched.';
revoke all on function app.customer_photo_asks(uuid, uuid) from public, anon, authenticated, service_role;

-- a row that goes, or lets go of its file: the file is to be removed now (one that is being uploaded keeps its own, later date)
create function app.customer_photo_file_free() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  if old.file_id is not null and (tg_op = 'DELETE' or new.file_id is distinct from old.file_id) then
    update workspace.customer_photo_files f set remove_after = app.outbox_now() where f.file_id = old.file_id and f.remove_after is null;
  end if;
  return null;
end;
$$;
revoke all on function app.customer_photo_file_free() from public, anon, authenticated, service_role;
create trigger customer_photos_file_free after update of file_id or delete on workspace.customer_photos for each row execute function app.customer_photo_file_free();

-- ------------------------------------------------------------------------------------------------------------------------------ the bucket and who may touch it
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('customer-photos', 'customer-photos', false, 5242880, array['image/jpeg'])
on conflict (id) do nothing;

create function app.customer_photos_worker() returns boolean
language sql
stable
security definer
set search_path = ''
as $$ select app.is_scheduler() $$;
revoke all on function app.customer_photos_worker() from public, anon, authenticated, service_role;
grant execute on function app.customer_photos_worker() to authenticated;

create function app.customer_photo_readable(p_name text) returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select case when p_name ~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}(_t)?\.jpg$' then
    exists (select 1 from workspace.customer_photos p
             where p.file_id = substr(p_name, 38, 36)::uuid and p.workspace_id = left(p_name, 36)::uuid and p.state = 'stored'
               and app.has_tenant_role(p.workspace_id, array['owner', 'admin', 'sales']::public.app_role[]))
    else false end
$$;
comment on function app.customer_photo_readable(text) is 'The storage rule of the bucket customer-photos: may the caller read this file? Only a member who reads the chats, and only while the photo is kept.';
revoke all on function app.customer_photo_readable(text) from public, anon, authenticated, service_role;
grant execute on function app.customer_photo_readable(text) to authenticated;

create policy customer_photos_objects_select on storage.objects for select to authenticated
  using (case when bucket_id = 'customer-photos' then app.customer_photo_readable(name) or app.customer_photos_worker() else false end);
create policy customer_photos_objects_insert on storage.objects for insert to authenticated
  with check (case when bucket_id = 'customer-photos' then app.customer_photos_worker() else false end);
create policy customer_photos_objects_delete on storage.objects for delete to authenticated
  using (case when bucket_id = 'customer-photos' then app.customer_photos_worker() else false end);

-- ------------------------------------------------------------------------------------------------------------------------------ the webhook: only the id
create function public.wa_customer_photo(p_tenant_id uuid, p_enquiry_id uuid, p_media_id text) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not app.is_channel_agent() then
    perform app.wa_error('deny');
  end if;
  if p_tenant_id is null or p_enquiry_id is null or p_media_id is null or p_media_id !~ '^[0-9]{5,40}$' then
    perform app.wa_error('invalid');
  end if;
  -- the person is held while this is written: an erasure at the same moment waits for it, and then takes the row with it
  perform 1 from public.enquiries e
     join public.leads l on l.tenant_id = e.tenant_id and l.id = e.lead_id
     join public.contacts k on k.tenant_id = l.tenant_id and k.id = l.contact_id
    where e.tenant_id = p_tenant_id and e.id = p_enquiry_id and e.channel = 'whatsapp' and e.media_kind = 'image' and k.erased_at is null
      for share of k;
  if not found then
    return jsonb_build_object('outcome', 'not_a_photo');
  end if;
  insert into workspace.customer_photos (enquiry_id, workspace_id, media_id) values (p_enquiry_id, p_tenant_id, p_media_id) on conflict (enquiry_id) do nothing;
  return jsonb_build_object('outcome', case when found then 'noted' else 'duplicate' end);
end;
$$;
comment on function public.wa_customer_photo(uuid, uuid, text) is 'The channel principal: the message just stored was a photo, and this is Meta''s id of it. The worker fetches it.';
revoke all on function public.wa_customer_photo(uuid, uuid, text) from public, anon, authenticated, service_role;
grant execute on function public.wa_customer_photo(uuid, uuid, text) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ the worker
-- the photos to fetch now, each with a fresh file id that is already written down for removal in an hour. Tried at most 6 times over a day and a half, and not after 6 days (Meta keeps a received picture 7 days)
create function public.scheduler_customer_photos_claim(p_limit integer default 5) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now  timestamptz := app.outbox_now();
  v_file uuid;
  v_out  jsonb := '[]'::jsonb;
  r      record;
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 20 then
    perform app.scheduler_error('invalid');
  end if;
  update workspace.customer_photos p set state = 'gone', media_id = null, file_id = null
   where p.state = 'waiting' and ((p.attempts >= 6 and p.next_try_at <= v_now) or p.noted_at <= v_now - interval '6 days');
  for i in 1 .. p_limit loop
    select p.enquiry_id, p.workspace_id, p.media_id, p.attempts, a.token_ref, a.phone_number_id into r
      from workspace.customer_photos p
      join integrations.whatsapp_accounts a on a.tenant_id = p.workspace_id and a.status = 'active'
     where p.state = 'waiting' and p.next_try_at <= v_now
       and not app.customer_photo_asks(p.workspace_id, p.enquiry_id)
     -- a fair share: a business that got three in the last minute waits while another one has a photo waiting
     order by (select count(*) from workspace.customer_photo_files f where f.workspace_id = p.workspace_id and f.created_at > v_now - interval '1 minute') >= 3, p.next_try_at, p.enquiry_id
     limit 1
       for update of p skip locked;
    exit when not found;
    insert into workspace.customer_photo_files (workspace_id, remove_after) values (r.workspace_id, v_now + interval '1 hour') returning file_id into v_file;
    update workspace.customer_photos p
       set file_id = v_file, attempts = p.attempts + 1,
           next_try_at = v_now + (array['2 minutes', '10 minutes', '1 hour', '6 hours', '12 hours', '12 hours']::interval[])[p.attempts + 1]
     where p.enquiry_id = r.enquiry_id;
    v_out := v_out || jsonb_build_array(jsonb_build_object('photo_id', r.enquiry_id, 'workspace_id', r.workspace_id, 'media_id', r.media_id, 'token_ref', r.token_ref, 'phone_number_id', r.phone_number_id, 'file_id', v_file));
  end loop;
  return v_out;
end;
$$;
comment on function public.scheduler_customer_photos_claim(integer) is 'The worker: the customers'' photos to fetch from Meta now.';
revoke all on function public.scheduler_customer_photos_claim(integer) from public, anon, authenticated, service_role;
grant execute on function public.scheduler_customer_photos_claim(integer) to authenticated;

-- both files are in storage. false: the person was erased meanwhile, or another attempt took over: the caller removes the files (they are down for removal in any case)
create function public.scheduler_customer_photo_stored(p_photo_id uuid, p_file_id uuid, p_width integer, p_height integer) returns boolean
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_photo_id is null or p_file_id is null or p_width is null or p_height is null or p_width not between 1 and 1280 or p_height not between 1 and 1280 then
    perform app.scheduler_error('invalid');
  end if;
  perform 1 from workspace.customer_photos p join workspace.customer_photo_files f on f.file_id = p.file_id
    where p.enquiry_id = p_photo_id and p.file_id = p_file_id and p.state = 'waiting' and f.remove_after > v_now
      for update of p, f;
  if not found then
    return false;
  end if;
  update workspace.customer_photo_files f set remove_after = null where f.file_id = p_file_id;
  update workspace.customer_photos p set state = 'stored', media_id = null, width = p_width, height = p_height where p.enquiry_id = p_photo_id;
  return true;
end;
$$;
comment on function public.scheduler_customer_photo_stored(uuid, uuid, integer, integer) is 'The worker: both files of this photo are in storage.';
revoke all on function public.scheduler_customer_photo_stored(uuid, uuid, integer, integer) from public, anon, authenticated, service_role;
grant execute on function public.scheduler_customer_photo_stored(uuid, uuid, integer, integer) to authenticated;

-- it did not work. p_final: it never will (Meta no longer has it, it is no photo); else it is tried again at the time the claim set.
-- p_uploading: it failed while a file was being sent. Storage may finish that later, so those files keep their date (an hour after the claim) instead of being looked for now and not found
create function public.scheduler_customer_photo_failed(p_photo_id uuid, p_file_id uuid, p_final boolean, p_uploading boolean) returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_photo_id is null or p_file_id is null or p_final is null or p_uploading is null then
    perform app.scheduler_error('invalid');
  end if;
  update workspace.customer_photos p
     set file_id = null, state = case when p_final then 'gone' else p.state end, media_id = case when p_final then null else p.media_id end
   where p.enquiry_id = p_photo_id and p.file_id = p_file_id and p.state = 'waiting';
  if not p_uploading then
    update workspace.customer_photo_files f set remove_after = app.outbox_now() where f.file_id = p_file_id and f.remove_after is not null;
  end if;
end;
$$;
comment on function public.scheduler_customer_photo_failed(uuid, uuid, boolean, boolean) is 'The worker: this attempt did not store the photo.';
revoke all on function public.scheduler_customer_photo_failed(uuid, uuid, boolean, boolean) from public, anon, authenticated, service_role;
grant execute on function public.scheduler_customer_photo_failed(uuid, uuid, boolean, boolean) to authenticated;

-- the files to remove now; first the photos past their 90 days let go of theirs
create function public.scheduler_customer_photo_removals(p_limit integer default 50) returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_limit is null or p_limit not between 1 and 200 then
    perform app.scheduler_error('invalid');
  end if;
  update workspace.customer_photos p set state = 'expired', file_id = null, width = null, height = null
   where p.state = 'stored' and p.noted_at <= v_now - make_interval(days => app.customer_photo_days());
  return coalesce((select jsonb_agg(jsonb_build_object('file_id', x.file_id, 'workspace_id', x.workspace_id))
                     from (select f.file_id, f.workspace_id from workspace.customer_photo_files f where f.remove_after <= v_now order by f.remove_after, f.file_id limit p_limit) x), '[]'::jsonb);
end;
$$;
comment on function public.scheduler_customer_photo_removals(integer) is 'The worker: the files of customers'' photos to take out of storage now (erased, 90 days old, or left by a failed attempt).';
revoke all on function public.scheduler_customer_photo_removals(integer) from public, anon, authenticated, service_role;
grant execute on function public.scheduler_customer_photo_removals(integer) to authenticated;

-- both files are really out of storage. A failed delete is not reported here: the file is handed out again, after the others
create function public.scheduler_customer_photo_removed(p_file_id uuid, p_done boolean) returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := app.outbox_now();
begin
  if not app.is_scheduler() then
    perform app.scheduler_error('deny');
  end if;
  if p_file_id is null or p_done is null then
    perform app.scheduler_error('invalid');
  end if;
  if not p_done then
    update workspace.customer_photo_files f set remove_after = v_now + interval '15 minutes' where f.file_id = p_file_id and f.remove_after <= v_now;
    return;
  end if;
  update workspace.customer_photos p set file_id = null where p.file_id = p_file_id and p.state = 'waiting';   -- an attempt that never reported back
  delete from workspace.customer_photo_files f where f.file_id = p_file_id and f.remove_after <= v_now;
end;
$$;
comment on function public.scheduler_customer_photo_removed(uuid, boolean) is 'The worker: the two files are out of storage (true), or could not be removed and are tried again in 15 minutes (false).';
revoke all on function public.scheduler_customer_photo_removed(uuid, boolean) from public, anon, authenticated, service_role;
grant execute on function public.scheduler_customer_photo_removed(uuid, boolean) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ the chat
create function public.conversation_customer_photos(p_tenant_id uuid, p_message_ids uuid[]) returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $$
begin
  if auth.uid() is null or p_tenant_id is null or not app.has_tenant_role(p_tenant_id, array['owner', 'admin', 'sales']::public.app_role[]) then
    perform app.wa_error('deny');
  end if;
  if p_message_ids is null or cardinality(p_message_ids) > 100 then
    perform app.wa_error('invalid');
  end if;
  return coalesce((
    -- "waiting" only while it can come any moment (5 minutes); a photo that takes longer, or that waits for "Is this a customer?", is shown with the old line until it is there
    select jsonb_agg(jsonb_build_object('message_id', p.enquiry_id,
                                        'state', case when p.state = 'waiting' and (p.noted_at <= app.outbox_now() - interval '5 minutes' or app.customer_photo_asks(p.workspace_id, p.enquiry_id)) then 'gone' else p.state end,
                                         'width', p.width, 'height', p.height)
                     || case when p.state = 'stored' then jsonb_build_object('bucket', 'customer-photos', 'path', p.workspace_id || '/' || p.file_id || '.jpg', 'thumb_path', p.workspace_id || '/' || p.file_id || '_t.jpg')
                             else '{}'::jsonb end)
      from workspace.customer_photos p where p.workspace_id = p_tenant_id and p.enquiry_id = any (p_message_ids)), '[]'::jsonb);
end;
$$;
comment on function public.conversation_customer_photos(uuid, uuid[]) is 'The photos of these messages of customers (Owner, Admin, Sales): the state, and while a photo is kept its place in storage. The API signs the addresses with the member''s own token.';
revoke all on function public.conversation_customer_photos(uuid, uuid[]) from public, anon, authenticated, service_role;
grant execute on function public.conversation_customer_photos(uuid, uuid[]) to authenticated;

-- ------------------------------------------------------------------------------------------------------------------------------ erasure
create function app.customer_photos_forget() returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from workspace.customer_photos p
   where p.workspace_id = new.tenant_id
     and p.enquiry_id in (select e.id from public.enquiries e where e.tenant_id = new.tenant_id
                             and (e.contact_id = new.id or e.lead_id in (select l.id from public.leads l where l.tenant_id = new.tenant_id and l.contact_id = new.id)));
  return null;
end;
$$;
comment on function app.customer_photos_forget() is 'An erased person: their photos can no longer be read at once, and the worker removes the files.';
revoke all on function app.customer_photos_forget() from public, anon, authenticated, service_role;
create trigger contacts_customer_photos_forget after update of erased_at on public.contacts
  for each row when (old.erased_at is null and new.erased_at is not null) execute function app.customer_photos_forget();

-- the whole workspace: before the contacts are marked (as 998853), whose trigger would delete the rows uncounted
do $patch$
declare
  v_def text := pg_get_functiondef('app.erase_tenant(public.erasure_requests)'::regprocedure);
  v_at constant text := $a$  delete from workspace.visit_asks where workspace_id = r.tenant_id;$a$;
begin
  if (length(v_def) - length(replace(v_def, v_at, ''))) / length(v_at) <> 1 then
    raise exception 'customer photos: app.erase_tenant is not the function this migration expects';
  end if;
  execute replace(v_def, v_at, $b$  delete from workspace.customer_photos where workspace_id = r.tenant_id;   -- 998890: the files follow (workspace.customer_photo_files)
  get diagnostics n = row_count;
  v_counts := app.erasure_add(v_counts, 'customer_photos.deleted', n);
$b$ || v_at);
end
$patch$;
