-- WhatsApp messages WITH a number: one person at a time (22 Dec 2026, review of #1669). public.wa_ingest_inbound looked the number up and inserted a new contact without a lock, and
-- public.contacts has no unique phone per workspace. Two messages of the same NEW number arriving together made two companies, contacts and leads. (Nothing was lost: the same message twice
-- failed on wa_events' unique key, the API answered 500 and Meta sent it again.) Now a transaction lock on (workspace, the number's keyed hash) is taken right after the account is found,
-- before the duplicate check.
-- A PATCH of the live definition (as 20261231978000 did for the marketing stop button), not a copy: everything else in the function stays exactly as it is. It stops if the line is not there once.
do $patch$
declare
  v_def text := pg_get_functiondef('public.wa_ingest_inbound(text, text, text, text, text, text, timestamptz, text, integer, boolean)'::regprocedure);
  v_old text := $q$  if exists (select 1 from integrations.wa_events e where e.tenant_id = a.tenant_id and e.kind = 'inbound' and e.external_id = p_wamid) then$q$;
  v_new text := $q$  -- one person at a time: two messages of the same NEW number at once must not make two contacts; taken BEFORE the duplicate check, so Meta's retry waits and is answered "duplicate"
  perform pg_advisory_xact_lock(hashtextextended('wa_person:' || a.tenant_id::text || ':' || p_phone_hmac, 0));
  if exists (select 1 from integrations.wa_events e where e.tenant_id = a.tenant_id and e.kind = 'inbound' and e.external_id = p_wamid) then$q$;
begin
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'wa_ingest_inbound has changed: the one-person lock patch no longer fits';
  end if;
  if position('pg_advisory_xact_lock' in v_def) > 0 then
    raise exception 'wa_ingest_inbound already takes a lock: look before patching';
  end if;
  execute replace(v_def, v_old, v_new);
end;
$patch$;
