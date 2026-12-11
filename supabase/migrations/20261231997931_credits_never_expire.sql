-- CREDITS NEVER EXPIRE (owner decision 10 Dec 2026). Until now a paid top-up lot got 36500 days (migration 992200) while the free start, a refund credit and a goodwill/adjustment credit got
-- pricing.settings.lot_days (90). Now every credit lot, whatever its source, gets the same far end date, and the lots that are still running are moved to it.
--   * "Never" is a far date and NOT null: pricing.wallet_lots.expires_at is NOT NULL and every reader tests expires_at > now(), so a null end date would count as ENDED (balance 0, spending refused).
--   * FREE CREDITS STILL GO FIRST (11 Dec). pricing.spend took the lot with the earliest end date, so the free start, refunds and goodwill (90 days) were spent before paid top-ups (100 years). With one far date for all
--     of them the order would turn into "oldest first", and a free or goodwill credit would be spent after a top-up bought before it. So the order now says it: lots that are not a top-up first, then by end date, then age.
--   * Nothing else changes: the balance, the debt rule (an open inbound debt is paid first by a top-up, refund or adjustment, with debt_paid_paise on the lot), the statement, the invoices.
--   * pricing.settings.lot_days stays as a column but nothing reads it any more.
--   * Lots that have ALREADY ended with credit left are NOT brought back here (the owner decides after seeing the list); they keep their end date.
-- pricing.credit is changed by an exact-text patch of the text that exists (the same pattern as 992680): if the function does not read exactly as expected the migration stops and changes nothing.
-- Way back: the file written by reports/release9n-credits-save.sh, run right BEFORE this migration (both old function texts and the old end dates).

do $patch$
declare
  v_def text;
  v_old text;
  v_new text;
begin
  v_def := pg_get_functiondef('pricing.credit(uuid,text,text,bigint)'::regprocedure);
  v_old := $q$now() + case when p_source = 'topup' then interval '36500 days' else make_interval(days => (select s.lot_days from pricing.settings s)) end)$q$;
  v_new := $q$now() + interval '36500 days')$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'pricing.credit has changed: the never-expire patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);

  -- free credits first: the same exact-text patch of pricing.spend
  v_def := pg_get_functiondef('pricing.spend(uuid,bigint)'::regprocedure);
  v_old := $q$order by l.expires_at, l.created_at, l.id for update$q$;
  v_new := $q$order by (l.source = 'topup'), l.expires_at, l.created_at, l.id for update$q$;
  if (length(v_def) - length(replace(v_def, v_old, ''))) / length(v_old) <> 1 then
    raise exception 'pricing.spend has changed: the free-credits-first patch no longer fits';
  end if;
  execute replace(v_def, v_old, v_new);
end
$patch$;

-- the lots that are still running move to created + 36500 days (what 992200 did for top-ups). Ended lots (expires_at <= now()) are left alone.
update pricing.wallet_lots
   set expires_at = created_at + interval '36500 days'
 where source in ('free_start', 'refund', 'adjustment')
   and expires_at > now()
   and expires_at < created_at + interval '36500 days';

comment on column pricing.settings.lot_days is 'SAFE: a number of days. Not read any more since 997931: every credit lot gets 36500 days (credits never expire).';
