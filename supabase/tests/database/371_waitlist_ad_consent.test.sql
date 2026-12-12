-- The advert-measurement tick (migration 20261231997980): stored with its time and notice version for a new entry only when ticked; callers that do not send it are served as before.
begin;
select no_plan();
create function pg_temp.j(p_phone text, p_ad boolean default null, p_version text default '2026-12-11') returns text language plpgsql as $$
begin
  if p_ad is null then
    return public.waitlist_join('Sita Devi', 'textiles', 'Guntur', p_phone, null, 'en', false, p_version) ->> 'status';
  end if;
  return public.waitlist_join('Sita Devi', 'textiles', 'Guntur', p_phone, null, 'en', false, p_version, p_ad) ->> 'status';
end $$;
create function pg_temp.row(p_digits text) returns text language sql as $$
  select coalesce(ad_notice_version, '-') || '|' || (ad_measurement_at is not null)::text from privacy.waitlist_entries where phone = '+' || p_digits
$$;

select is((select count(*)::int from pg_proc where proname = 'waitlist_join' and pronamespace = 'public'::regnamespace), 1, 'A1 one function, not two');
select ok(has_function_privilege('anon', 'public.waitlist_join(text,text,text,text,text,text,boolean,text,boolean)', 'execute'), 'A2 the public door is still open');
select is(pg_temp.j('+91 90000 11111'), 'joined', 'B1 without the argument');
select is(pg_temp.row('919000011111'), '-|false', 'B2 nothing is recorded');
select is(pg_temp.j('+91 90000 22222', true), 'joined', 'B3 ticked');
select is(pg_temp.row('919000022222'), '2026-12-11|true', 'B4 the time and the notice version are kept');
select is(pg_temp.j('+91 90000 33333', false), 'joined', 'B5 not ticked');
select is(pg_temp.row('919000033333'), '-|false', 'B6 nothing');
select is(pg_temp.j('+91 90000 11111', true), 'already_joined', 'C1 a repeat that ticks');
select is(pg_temp.row('919000011111'), '-|false', 'C2 sends nothing, so records nothing');
select * from finish();
rollback;
