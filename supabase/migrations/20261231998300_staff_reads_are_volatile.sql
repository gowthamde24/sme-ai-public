-- 16 Dec 2026 (independent review of the Release C bundle): admin.staff_check WRITES (it opens and refreshes the staff session in admin.sessions), so a function that calls it must be VOLATILE. A STABLE one runs in a
-- read-only transaction and fails with 25006 (the API answers 502), exactly as public.admin_abandoned_calls did (migration 998172). Six staff reads were declared STABLE and call admin.staff_check: the four new ones of this
-- release (admin_privacy_queue, admin_privacy_grievances, admin_telephony_stock_db, admin_provider_expiries_list) and two older ones (admin_notices_list of 998150, admin_ai_watch). Only the volatility changes.
-- Way back: `alter function ... stable` (it would break them again).
alter function public.admin_privacy_queue(integer) volatile;
alter function public.admin_privacy_grievances(text, timestamptz, uuid, integer) volatile;
alter function public.admin_telephony_stock_db() volatile;
alter function public.admin_provider_expiries_list() volatile;
alter function public.admin_notices_list() volatile;
alter function public.admin_ai_watch() volatile;
