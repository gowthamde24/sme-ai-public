-- Every request that comes through the API runs with `safeupdate` on (role authenticator), which refuses an UPDATE or DELETE without a WHERE (SQLSTATE 21000), also inside a SECURITY DEFINER function.
-- pgTAP runs as the owner, without that library, so such a function passes its own tests and fails in production (21 Dec 2026: the LAUNCH button and six other console buttons; migration 20261231998560).
-- This test reads the text of EVERY function of ours. The real proof through the API is tests/integration/test_console_settings_api.py.
begin;
select plan(7);

-- the first statement without a WHERE of its own in a function's text, or null. Comments and quoted text are removed; then the innermost brackets are read and removed again and again, so a WHERE inside a
-- sub-select never counts for the statement around it, and a statement inside brackets (a CTE) is read by itself.
create function pg_temp.unguarded(p_src text) returns text language plpgsql immutable as $f$
declare
  s text := lower(p_src);
  part text;
  stmt text;
begin
  s := regexp_replace(s, '--[^\n]*', ' ', 'g');
  s := regexp_replace(s, '''(?:[^'']|'''')*''', '''''', 'g');
  s := regexp_replace(s, '\s+', ' ', 'g');
  loop
    foreach part in array coalesce((select array_agg(m[1]) from regexp_matches(s, '\(([^()]*)\)', 'g') m), array[]::text[]) || case when s ~ '\([^()]*\)' then array[]::text[] else array[s] end loop
      foreach stmt in array string_to_array(part, ';') loop
        if stmt ~ '(\mupdate (only )?[a-z_][a-z_0-9.]*( as)?( [a-z_][a-z_0-9]*)? set\M|\mdelete from\M)' and stmt !~ '\mdo update\M'
           and substring(stmt from '(?:\mupdate (?:only )?[a-z_][a-z_0-9.]*(?: as)?(?: [a-z_][a-z_0-9]*)? set\M|\mdelete from\M)(.*)$') !~ '\mwhere\M' then
          return btrim(left(stmt, 160));
        end if;
      end loop;
    end loop;
    exit when s !~ '\([^()]*\)';
    s := regexp_replace(s, '\([^()]*\)', ' ', 'g');
  end loop;
  return null;
end $f$;

select isnt(pg_temp.unguarded('begin update signup.settings set open = true, updated_at = now(); end'), null, 'A1: an UPDATE without a WHERE is found');
select isnt(pg_temp.unguarded('begin update a.b set x = (select y from c where z = 1); end'), null, 'A2: a WHERE inside a sub-select does not count');
select isnt(pg_temp.unguarded('with d as (delete from a.b returning id) select 1 from d where true'), null, 'A3: a statement in a CTE is read by itself');
select is(pg_temp.unguarded('begin update a.b t set x = 1 where t.id = 2; delete from a.b where true; insert into a.b values (1) on conflict (id) do update set x = 2; select 1 for update; end'), null, 'A4: guarded statements, an upsert and a row lock pass');
select is(pg_temp.unguarded($q$begin raise notice 'update a.b set x = 1'; -- delete from a.b
 end$q$), null, 'A5: quoted text and comments are not statements');

select cmp_ok((select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname in ('public', 'app', 'admin', 'signup', 'ops', 'pricing')), '>', 500::bigint, 'B1: the functions are really read');
select is((select coalesce(string_agg(n.nspname || '.' || p.proname || ': ' || pg_temp.unguarded(p.prosrc), E'\n' order by 1), '')
             from pg_proc p join pg_namespace n on n.oid = p.pronamespace join pg_language l on l.oid = p.prolang
            where l.lanname in ('plpgsql', 'sql') and n.nspname in ('public', 'app', 'admin', 'signup', 'ops', 'pricing', 'billing', 'privacy', 'integrations', 'telephony', 'workspace')
              and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e')
              and pg_temp.unguarded(p.prosrc) is not null), '', 'B2: no function of ours has an UPDATE or DELETE without a WHERE');

select * from finish();
rollback;
