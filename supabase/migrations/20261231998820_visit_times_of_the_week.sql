-- A caller asked on a Friday evening for an appointment on MONDAY and heard that it is not possible, while Saturday was offered (25 Dec 2026). The shop was open on Monday: public.visit_slots_for_call had only been asked for three days
-- (six or twelve times), so the assistant did not know Monday at all, and nothing told it which days are closed or full.
-- Now the function can be asked for the WHOLE WEEK: eight days (today and the next seven, so that "next Friday", said on a Friday, is in it) and up to 800 times (a shop open day and night with visits of 15 minutes has 768). Asked for MORE THAN TWELVE times it answers for every day:
--   * EVERY free time, so that a time the caller names can be agreed to and booked (the API says them to the assistant as ranges, app/telephony/visit_week.py);
--   * a day without one is a row of its own, {"date", "none"}: closed (the week or a closed date), full (open, no place left), over (open today, nothing left today).
-- Asked for twelve times or fewer it is as before, the parts of the day of seven to twelve included (migration 20261231998812): the calls of an older API, and the WhatsApp offer (public.appointment_offer_slots, at most five).
-- A PATCH of the live definition; it stops unless each line is there exactly once. No data is changed; rights and search_path stay (create or replace keeps them).
-- Any release order works: an older API never asks for more than twelve; a newer API without this migration is refused (22023) and asks as before.
-- Way back: the reverse replaces.
do $patch$
declare
  v_def text := pg_get_functiondef('public.visit_slots_for_call(uuid, integer, integer)'::regprocedure);
  v_old text[] := array[
    $q$p_days not between 1 and 7 or$q$,
    $q$p_limit not between 1 and 12 then$q$,
    $q$continue when p_limit > 6 and ($q$,
    $q$    end loop;
    exit when jsonb_array_length(v_out) >= p_limit;$q$];
  v_new text[] := array[
    $q$p_days not between 1 and 8 or$q$,
    $q$p_limit not between 1 and 800 then$q$,
    $q$continue when p_limit between 7 and 12 and ($q$,
    $q$    end loop;
    if p_limit > 12 and v_had = 0 then   -- the whole week: a day without a free time is named, never left out
      v_out := v_out || jsonb_build_array(jsonb_build_object('date', v_day, 'none', case
        when not (v_plan ->> 'open')::boolean then 'closed'
        when exists (select 1 from jsonb_array_elements(v_plan -> 'slots') y where (y ->> 'starts_at')::timestamptz >= v_now + interval '30 minutes') then 'full'
        else 'over' end));
    end if;
    exit when jsonb_array_length(v_out) >= p_limit;$q$];
begin
  for i in 1 .. array_length(v_old, 1) loop
    if (length(v_def) - length(replace(v_def, v_old[i], ''))) / length(v_old[i]) <> 1 then
      raise exception 'visit_slots_for_call has changed: the whole-week patch no longer fits (%)', i;
    end if;
    v_def := replace(v_def, v_old[i], v_new[i]);
  end loop;
  execute v_def;
end
$patch$;
