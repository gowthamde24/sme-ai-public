-- Number renewal, part 2 (31 Dec 2026): the numbers list also says the rent status (active | grace | held), the renewal state rent_state (active |
-- due_soon | grace | held | released) and release_on, so the renewal card can show them with its
-- buttons. One more key in each row; the API builds its answer from named keys, so the live API ignores it: database first is safe.
-- patched-in-place-ok: public.numbers_list (its 998410 form; exact-once text checks)
-- Way back: the two replacements below, the other way round.

set local lock_timeout = '5s';

do $patch$
declare
  v_def text := pg_get_functiondef('public.numbers_list(uuid)'::regprocedure);
  v_old1 constant text := E'           r.paid_until, coalesce(r.renew, true) as renews\n      from public.phone_numbers n';
  v_new1 constant text := E'           r.paid_until, coalesce(r.renew, true) as renews, r.status as rent_status,\n'
                       || $e$           case when exists (select 1 from ops.number_purchases px where px.number = n.number and px.state = 'released') then 'released'                 when r.status = 'held' then 'held' when r.status = 'grace' then 'grace'                 when r.status = 'active' and r.paid_until <= now() + interval '7 days' then 'due_soon' else 'active' end as rent_state,
           case when r.status = 'held' then to_char(date_trunc('month', ((coalesce(r.held_at, now()) + interval '7 days') at time zone 'Asia/Kolkata')) + interval '1 month - 1 day', 'YYYY-MM-DD')                 when not r.renew then to_char(r.paid_until at time zone 'Asia/Kolkata', 'YYYY-MM-DD') end as release_on$e$ || E'\n      from public.phone_numbers n';
  v_old2 constant text := E'(select s.extra_number_paise from pricing.settings s), null::timestamptz, true\n';
  v_new2 constant text := E'(select s.extra_number_paise from pricing.settings s), null::timestamptz, true, null::text, null::text, null::text\n';
begin
  if (length(v_def) - length(replace(v_def, v_old1, ''))) / length(v_old1) <> 1 or (length(v_def) - length(replace(v_def, v_old2, ''))) / length(v_old2) <> 1 then
    raise exception 'numbers list: public.numbers_list is not the 998410 function';
  end if;
  execute replace(replace(v_def, v_old1, v_new1), v_old2, v_new2);
end
$patch$;
