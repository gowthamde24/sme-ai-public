-- A caller who asked "can I come tomorrow evening?" was offered noon or one o'clock (24 Dec 2026). public.visit_slots_for_call gave the EARLIEST free times, six in all: at 11 in the morning all six were of today, and an evening was never in the list.
-- Now a list of more than five holds at most the first free time of each part of a day (before 12:00, before 17:00, before 19:00, later), so twelve times cover three days. The WhatsApp offer (public.appointment_offer_slots, at most five
-- numbered times) asks for five or fewer and is as before.
-- A PATCH of the live definition; it stops unless each line is there exactly once. No data is changed; rights and search_path stay (create or replace keeps them).
-- Any release order works: an older API (six times) gets today's four and two of the next day; a newer API without this migration gets the earliest twelve.
-- Way back: the reverse replaces.
do $patch$
declare
  v_def text := pg_get_functiondef('public.visit_slots_for_call(uuid, integer, integer)'::regprocedure);
  v_old text[] := array[
    $q$  v_plan  jsonb;$q$,
    $q$    v_day := v_today + i;$q$,
    $q$      continue when (app.visit_places($q$,
    $q$      v_out := v_out || jsonb_build_array($q$];
  v_new text[] := array[
    $q$  v_plan  jsonb;
  v_part  integer;
  v_had   integer;$q$,
    $q$    v_day := v_today + i;
    v_had := 0;$q$,
    $q$      v_part := case when s ->> 'start' < '12:00' then 1 when s ->> 'start' < '17:00' then 2 when s ->> 'start' < '19:00' then 3 else 4 end;
      continue when p_limit > 5 and v_part = v_had;   -- this part of the day has its time
      continue when (app.visit_places($q$,
    $q$      v_had := v_part;
      v_out := v_out || jsonb_build_array($q$];
begin
  for i in 1 .. array_length(v_old, 1) loop
    if (length(v_def) - length(replace(v_def, v_old[i], ''))) / length(v_old[i]) <> 1 then
      raise exception 'visit_slots_for_call has changed: the parts-of-the-day patch no longer fits (%)', i;
    end if;
    v_def := replace(v_def, v_old[i], v_new[i]);
  end loop;
  execute v_def;
end
$patch$;
