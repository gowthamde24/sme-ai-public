-- Admin console: each row of the early-access list carries its staff status (new, reached, set_up, closed), so the table can show and change it.
-- An exact-text patch of public.admin_early_access_requests (migration 20261231997930): it stops if the function is not the one expected. Nothing else changes.
do $patch$
declare
  v_def  text := pg_get_functiondef('public.admin_early_access_requests(integer, timestamptz, uuid)'::regprocedure);
  v_old1 constant text := $o$(w.inbox_sent_at is not null) as hello_sent,$o$;
  v_old2 constant text := $o$'hello_sent', p.hello_sent)$o$;
begin
  if position('p.status' in v_def) > 0 then
    return;
  end if;
  if (length(v_def) - length(replace(v_def, v_old1, ''))) <> length(v_old1) or (length(v_def) - length(replace(v_def, v_old2, ''))) <> length(v_old2) then
    raise exception 'early access status: admin_early_access_requests is not the function this migration expects';
  end if;
  v_def := replace(v_def, v_old1, $n$(w.inbox_sent_at is not null) as hello_sent, w.staff_status as status,$n$);
  v_def := replace(v_def, v_old2, $n$'hello_sent', p.hello_sent, 'status', p.status)$n$);
  execute v_def;
end
$patch$;
