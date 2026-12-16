-- 16 Dec 2026 (owner: inbound AND outbound calls at launch): the worker's speed-to-lead calls are placed by the API (the answer URL, the VoiceLink routing and the call's goal live in the API's memory), so the worker
-- asks the API over HTTP with its own scheduler token (POST /v1/internal/outreach/dial). The API must know the caller IS the registered scheduler before it places anything: this function answers yes for the
-- scheduler account and raises 42501 for everybody else. It reads nothing and writes nothing. Additive. Way back: drop function public.scheduler_check().
create function public.scheduler_check() returns jsonb language plpgsql stable security definer set search_path = '' as
$$
begin
  if auth.uid() is null or not app.is_scheduler() then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  return jsonb_build_object('scheduler', true);
end $$;
revoke all on function public.scheduler_check() from public, anon;
grant execute on function public.scheduler_check() to authenticated;
