-- Migration 20261231997891: with the switch on, a signed-in person makes a workspace only with a terms record; off, as before.
begin;
select no_plan();
select tests.seed_two_tenants();

create function pg_temp.make(p_user text, p_slug text) returns text language plpgsql as $$
begin
  perform tests.as_aal('aal2');
  return tests.scalar_as(tests.uid(p_user), format($q$select (public.create_tenant('New shop', %L)).slug$q$, p_slug));
exception when others then return 'ERR:' || sqlstate;
end $$;

select is((select enabled::text from public.platform_flags where key = 'terms_required_for_workspace'), 'false', 'A1 off until the operator switches it on');
select is(pg_temp.make('outsider', 'new-shop-one'), 'new-shop-one', 'A2 off: as before');

select lives_ok($q$select app.operator_set_terms_required(true)$q$, 'B0 switched on');
select is(pg_temp.make('x1', 'new-shop-two'), 'ERR:SM308', 'B1 no terms record: no workspace');
select is((select count(*)::text from public.tenants where slug = 'new-shop-two'), '0', 'B2 nothing is left behind');
insert into public.terms_acceptances (user_id, terms_version) values (tests.uid('x1'), '2026-12-02');
select is(pg_temp.make('x1', 'new-shop-two'), 'new-shop-two', 'B3 with the record: made');
select lives_ok($q$insert into public.tenants (name, slug) values ('Operator made', 'operator-made')$q$, 'B4 the operator is not asked');

select ok(not has_function_privilege('authenticated', 'app.operator_set_terms_required(boolean)', 'execute'), 'C1 only the operator switches it');

select * from finish();
rollback;
