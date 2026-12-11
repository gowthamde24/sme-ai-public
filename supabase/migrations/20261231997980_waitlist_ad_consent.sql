-- The early-access form's tick for advert measurement is kept as proof (11 Dec 2026, owner; docs/contracts/ad-measurement.md): when the person agreed, and the privacy-notice version they saw.
-- Recorded only for a NEW entry whose visitor ticked the box while the measurement is on. The row's own life applies: removed 12 months after joining, or when the operator removes the entry.
-- `waitlist_join` takes one more argument with a default, so an API that does not send it is served as before. APPLY THIS BEFORE META_CAPI_LEAD IS SWITCHED ON.

alter table privacy.waitlist_entries add column ad_measurement_at timestamptz, add column ad_notice_version text check (ad_notice_version ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$');
alter table privacy.waitlist_entries add constraint waitlist_entries_ad_consent_has_its_version check ((ad_measurement_at is null) = (ad_notice_version is null));
comment on column privacy.waitlist_entries.ad_measurement_at is 'SAFE: when the person agreed to advert measurement. CLEAN-EXEMPT: timestamp';
comment on column privacy.waitlist_entries.ad_notice_version is 'SAFE: a version label. CLEAN-EXEMPT: pattern CHECK';

do $patch$
declare
  v_def  text := pg_get_functiondef('public.waitlist_join(text,text,text,text,text,text,boolean,text)'::regprocedure);
  v_old  text;
  v_new  text;
begin
  for v_old, v_new in values
    ($o$p_notice_version text)$o$, $n$p_notice_version text, p_ad_measurement boolean DEFAULT false)$n$),
    ($o$notice_version, consented_at, created_at)$o$, $n$notice_version, consented_at, created_at, ad_measurement_at, ad_notice_version)$n$),
    ($o$p_notice_version, v_now, v_now);$o$, $n$p_notice_version, v_now, v_now, case when p_ad_measurement then v_now end, case when p_ad_measurement then p_notice_version end);$n$)
  loop
    if (length(v_def) - length(replace(v_def, v_old, ''))) <> length(v_old) then
      raise exception 'public.waitlist_join does not read as expected (%)', v_old;
    end if;
    v_def := replace(v_def, v_old, v_new);
  end loop;
  drop function public.waitlist_join(text, text, text, text, text, text, boolean, text);
  execute v_def;
end
$patch$;
revoke all on function public.waitlist_join(text, text, text, text, text, text, boolean, text, boolean) from public;
grant execute on function public.waitlist_join(text, text, text, text, text, text, boolean, text, boolean) to anon, authenticated;
