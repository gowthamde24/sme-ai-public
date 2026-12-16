-- A function declared STABLE (or IMMUTABLE) must not write: the database refuses it in a read-only transaction (25006) and the API answers 502. Found 15 Dec 2026 in public.admin_abandoned_calls (migration
-- 20261231998172). This keeps the whole public schema honest: no non-volatile function may call the staff log or write a table. Real catalogue, rolled back.
begin;
select no_plan();

select is((select provolatile::text from pg_proc where oid = 'public.admin_abandoned_calls(integer)'::regprocedure), 'v', 'A1 the abandoned-call report is volatile (it writes the staff log)');
select is((select coalesce(string_agg(p.proname, ', ' order by p.proname), '') from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where n.nspname = 'public' and p.prokind = 'f' and p.provolatile in ('s', 'i') and p.prosrc ~* '(?n)(admin\.log\s*\(|^\s*insert\s+into|^\s*update\s+[a-z_.]+\s+set|^\s*delete\s+from|perform\s+pricing\.(credit|debit|invoice))'), '', 'A2 no stable or immutable function in public writes the staff log or a table');

-- admin.staff_check refreshes the staff session (a write): a non-volatile function that calls it fails in a read-only transaction (25006). Found by the review of the Release C bundle, 16 Dec 2026 (migration 998300).
select is((select coalesce(string_agg(n.nspname || '.' || p.proname, ', ' order by p.proname), '') from pg_proc p join pg_namespace n on n.oid = p.pronamespace
            where n.nspname in ('public', 'admin', 'app') and p.prokind = 'f' and p.provolatile in ('s', 'i') and p.prosrc ~* 'admin\.staff_check\s*\('), '', 'B1 no STABLE or IMMUTABLE function calls admin.staff_check');
select is((select provolatile::text from pg_proc where oid = 'public.admin_notices_list()'::regprocedure), 'v', 'B2 the staff notice list is volatile');
select is((select provolatile::text from pg_proc where oid = 'public.admin_ai_watch()'::regprocedure), 'v', 'B3 the staff AI watch is volatile');

select * from finish();
rollback;
