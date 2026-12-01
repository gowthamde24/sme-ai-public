-- Find customers (1 Dec 2026): the stored one-line reason must hold nothing of Google's. It ended with the review count, and for a business of no known buyer type it began with Google's own category word. Both are taken out of the
-- stored rows; new rows are written without them (app/lead_finder/decide.py reason_line).
update public.prospects set fit_reason = regexp_replace(fit_reason, '; [0-9]+ reviews$', '') where fit_reason ~ '; [0-9]+ reviews$';
update public.prospects set fit_reason = 'Business' || substr(fit_reason, length(split_part(fit_reason, ';', 1)) + 1)
 where source = 'google_maps' and (fit_reason like '%; not a buyer of what we sell' or fit_reason like '%; not an organisation we look for') and split_part(fit_reason, ';', 1) <> 'Business';
