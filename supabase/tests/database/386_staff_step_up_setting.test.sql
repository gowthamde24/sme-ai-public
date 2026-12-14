-- 14 Dec 2026 (migration 20261231998055): the authenticator code is asked at sign-in only. admin.second_confirm() does nothing while admin.step_up_settings.required is false, and refuses an old or missing code
-- (SM948) when it is true; the setting is changed only by the operator function.
begin;
select no_plan();

create function pg_temp.sc() returns text language plpgsql as $$
begin perform admin.second_confirm(); return 'ok'; exception when others then return sqlstate; end $$;

select is((select required from admin.step_up_settings), false, 'A1 by default no code is asked again');
select is(pg_temp.sc(), 'ok', 'A2 ... and a staff action with no fresh code passes the step-up');
select is((select count(*) from admin.step_up_settings), 1::bigint, 'A3 one row');
select is(has_table_privilege('authenticated', 'admin.step_up_settings', 'select'), false, 'A4 no client can read the setting');
select is(has_function_privilege('authenticated', 'app.operator_set_staff_step_up(boolean)', 'execute'), false, 'A5 no client can change it');

select app.operator_set_staff_step_up(true);
select is(pg_temp.sc(), 'SM948', 'B1 switched back on: an old or missing code is refused again (the previous behaviour)');
select app.operator_set_staff_step_up(false);
select is(pg_temp.sc(), 'ok', 'B2 switched off again');

select * from finish();
rollback;
