-- 14 Dec 2026 (owner): the staff console asks for the authenticator code at SIGN-IN only, not again on each action. The per-action step-up is the single function admin.second_confirm() (called by 18 staff functions:
-- goodwill credit, take back credits, invoice credit notes, resend invoice, the console actions of 998000, ...). It now reads one setting, admin.step_up_settings.required, which is FALSE (no extra code); with TRUE
-- the old behaviour is back at once (a code entered in the last 5 minutes, else SM948 "enter your second factor again"). KEPT everywhere: the two-step sign-in (aal2), the 30-minute idle session end, the typed
-- confirmation words, the reason, and the audit row of every action.
-- Additive only: one one-row table, one exact-text patch of admin.second_confirm (stops if its text is not found once), one operator function. No table, column or function is dropped.
-- Way back (to the old behaviour): select app.operator_set_staff_step_up(true);

create table admin.step_up_settings (
  only_row   boolean primary key default true check (only_row),
  required   boolean not null default false,
  changed_at timestamptz not null default now()
);
insert into admin.step_up_settings (only_row, required) values (true, false);
alter table admin.step_up_settings enable row level security;
alter table admin.step_up_settings force row level security;
revoke all on admin.step_up_settings from public, anon, authenticated, service_role;
comment on table admin.step_up_settings is 'One row. required = whether a staff action asks for a fresh authenticator code (default false: only the sign-in does). Written only by app.operator_set_staff_step_up.';

do $patch$
declare
  v_def text := pg_get_functiondef('admin.second_confirm()'::regprocedure);
  v_old constant text := E'begin\n  select max((e ->> ''timestamp'')::bigint)';
  v_new constant text := E'begin\n  if not coalesce((select s.required from admin.step_up_settings s), false) then\n    return;   -- 14 Dec 2026: the code is asked at sign-in only (admin.step_up_settings.required = false)\n  end if;\n  select max((e ->> ''timestamp'')::bigint)';
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'admin.second_confirm is not the function this migration expects';
  end if;
  execute replace(v_def, v_old, v_new);
end $patch$;

create function app.operator_set_staff_step_up(p_required boolean) returns void
language plpgsql set search_path = '' as
$$
begin
  if p_required is null then
    raise exception 'invalid input' using errcode = '22023';
  end if;
  update admin.step_up_settings set required = p_required, changed_at = now() where only_row;
end $$;
revoke all on function app.operator_set_staff_step_up(boolean) from public, anon, authenticated, service_role;
