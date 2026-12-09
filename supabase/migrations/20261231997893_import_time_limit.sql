-- A large file is imported in parts of 500 rows, one call each. A signed-in call is cut off after 8 seconds, which a part of a 5,000-row file can pass on a busy database (the import then fails half way).
-- These two functions, whose input is bounded, may take up to 60 seconds each. PostgREST applies a function's own statement_timeout to its call (as for execute_erasure, 20261010090200).
-- Reverse: alter function ... reset statement_timeout for both.
alter function public.import_lead_rows(uuid, uuid, jsonb, text, boolean) set statement_timeout = '60s';
alter function public.lead_intake_apply(uuid, uuid, uuid, integer, text, text, uuid, jsonb, bigint, boolean, boolean) set statement_timeout = '60s';
