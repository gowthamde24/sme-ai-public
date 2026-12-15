-- 14 Dec 2026 (owner: Meta tracking is ON at launch, cookie option B): a person who signs up may tick an optional box "Tell Meta that I signed up". The tick is PROOF kept in the database (who, which event, which privacy notice,
-- when) BEFORE any event is sent; one tick per person; the API then sends the "Lead" event once (docs/contracts/ad-measurement.md). Nothing is stored for a person who does not tick.
-- Additive: one table, one function. Way back: drop the function and the table; nothing else depends on them.

create table signup.ad_consents (
  user_id        uuid primary key,
  event_id       text not null unique check (event_id ~ '^[A-Za-z0-9._:-]{8,64}$'),
  notice_version text not null check (notice_version ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'),
  accepted_at    timestamptz not null default now()
);
alter table signup.ad_consents enable row level security;
alter table signup.ad_consents force row level security;
revoke all on signup.ad_consents from public, anon, authenticated, service_role;
comment on column signup.ad_consents.user_id is 'PII: the person who ticked (an id, no name). CLEAN-EXEMPT: uuid';
comment on column signup.ad_consents.event_id is 'SAFE: a random id made by the browser for the event. CLEAN-EXEMPT: pattern CHECK';
comment on column signup.ad_consents.notice_version is 'SAFE: a date label. CLEAN-EXEMPT: pattern CHECK';
comment on table signup.ad_consents is 'Proof of the optional ad-measurement tick at sign-up. SAFE: no contact data.';

-- the person's own call: true the first time (the API then sends the event), false for a repeat
create function public.signup_ad_measurement(p_event_id text, p_notice_version text) returns jsonb
language plpgsql security definer set search_path = '' as
$$
declare v_uid uuid := auth.uid(); v_n integer;
begin
  if v_uid is null then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_event_id is null or p_event_id !~ '^[A-Za-z0-9._:-]{8,64}$' or p_notice_version is null or p_notice_version !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  insert into signup.ad_consents (user_id, event_id, notice_version) values (v_uid, p_event_id, p_notice_version) on conflict do nothing;
  get diagnostics v_n = row_count;
  return jsonb_build_object('fresh', v_n = 1);
end $$;
revoke all on function public.signup_ad_measurement(text, text) from public, anon;
grant execute on function public.signup_ad_measurement(text, text) to authenticated;
