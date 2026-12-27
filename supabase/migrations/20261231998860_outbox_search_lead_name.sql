-- The Outbox search also finds the lead's own name (27 Dec 2026). docs/contracts/outbox.md.
--
-- public.outbox_list and public.outbox_summary (20261111090000) matched the customer filter against the company's name and the name of the message's contact only. A message whose contact is not
-- set, or another person of the same lead, was not found by the name the lead goes by (the lead's own contact, leads.contact_id). Now that name is matched too. Still never the words of a message,
-- and the same role check as before (Owner, Admin, Sales). An erased contact's name is already a tombstone, so it finds nothing.
-- WAY BACK (a new migration): put back the two texts that the patches below replace (each names its old text).

set local lock_timeout = '5s';

do $patch$
declare
  v_def text;
  v_old text;
  r     record;
begin
  for r in select * from (values
    ('public.outbox_list(uuid, text, text, date, date, integer, timestamptz, uuid)'::regprocedure),
    ('public.outbox_summary(uuid, text, date, date)'::regprocedure)
  ) as x(fn) loop
    v_def := pg_get_functiondef(r.fn);
    foreach v_old in array array[
      $a$left join public.contacts k on k.tenant_id = m.tenant_id and k.id = m.contact_id$a$,
      $a$or k.full_name ilike v_like escape '\')$a$] loop
      if char_length(v_def) - char_length(replace(v_def, v_old, '')) <> char_length(v_old) then
        raise exception 'outbox search lead name: % is not the one this migration was written for: %', r.fn, left(v_old, 60);
      end if;
    end loop;
    v_def := replace(v_def, $a$left join public.contacts k on k.tenant_id = m.tenant_id and k.id = m.contact_id$a$,
                     $b$left join public.contacts k on k.tenant_id = m.tenant_id and k.id = m.contact_id
        left join public.contacts lc on lc.tenant_id = l.tenant_id and lc.id = l.contact_id   -- 998860: the lead's own name$b$);
    v_def := replace(v_def, $a$or k.full_name ilike v_like escape '\')$a$, $b$or k.full_name ilike v_like escape '\' or lc.full_name ilike v_like escape '\')$b$);
    execute v_def;
  end loop;
end;
$patch$;
