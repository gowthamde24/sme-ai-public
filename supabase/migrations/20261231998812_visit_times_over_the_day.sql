-- A caller who asked "can I come tomorrow evening?" was offered noon or one o'clock (24 Dec 2026). public.visit_slots_for_call gave the EARLIEST free times, six in all: at 11 in the morning all six were of today, and an evening was never in the list.
-- Now a list of MORE THAN SIX holds at most the first free time of each part of a day (06:00 to 12:00, to 17:00, to 19:00, later), so twelve times cover three days. Only a shop one simply walks into asks for twelve. Every other call (six) and
-- the WhatsApp offer (public.appointment_offer_slots, at most five numbered times) get the earliest times, as before.
-- A PATCH of the live definition; it stops unless each line is there exactly once. No data is changed; rights and search_path stay (create or replace keeps them).
-- Any release order works: an older API asks for six and is as before; a newer API without this migration gets the earliest twelve.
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
      continue when p_limit > 6 and (v_part = v_had or s ->> 'start' < '06:00' and v_plan -> 'slots' -> -1 ->> 'start' >= '06:00');   -- this part of the day has its time; nobody is offered 00:00 at a shop that never closes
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
