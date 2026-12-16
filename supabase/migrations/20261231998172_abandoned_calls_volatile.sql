-- 16 Dec 2026: the staff report GET /v1/admin/compliance/abandoned-calls answered 502 on every revision since migration 20261231992610. public.admin_abandoned_calls was declared STABLE but writes the staff log
-- (admin.log), so the database refused it in a read-only transaction (sqlstate 25006) and the API turned that into a 502. A function that writes is VOLATILE. It was the only stable function that writes (scanned
-- 15 Dec 2026); the pgTAP file 402 now keeps it that way for every function in public. Way back: alter function public.admin_abandoned_calls(integer) stable (and the report fails again).
alter function public.admin_abandoned_calls(integer) volatile;
