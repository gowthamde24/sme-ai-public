-- A purchase alone is never the person's request for a call (migration 20261231993200; owner, 30 Nov 2026, replacing the 19 Nov rule). Who counts as a prospect does not change.
begin;
select no_plan();
select tests.seed_two_tenants();
select tests.seed_crm();
select tests.seed_t008();
select tests.seed_t009();
select tests.seed_orders();
select tests.open_gate('a');

-- A. an order that has money in, three days old, and nothing else: no proof
alter table public.orders disable trigger user;
update public.orders set state = 'advance_paid', updated_at = now() - interval '3 days' where id = tests.rid('a_order');
alter table public.orders enable trigger user;
-- (whatever else the fixture holds is made old, so that the order is all there is)
set constraints all immediate;   -- 998895: enquiries carry a deferred trigger; an ALTER TABLE cannot run with its events pending
alter table public.lead_arrivals disable trigger user;
alter table public.enquiries disable trigger user;
update public.lead_arrivals set received_at = now() - interval '40 days' where tenant_id = tests.tid('a') and contact_id = tests.rid('a_contact');
update public.enquiries set received_at = now() - interval '40 days' where tenant_id = tests.tid('a') and contact_id = tests.rid('a_contact');
alter table public.lead_arrivals enable trigger user;
alter table public.enquiries enable trigger user;
update public.leads set source = 'walk_in' where tenant_id = tests.tid('a') and contact_id = tests.rid('a_contact');
select is(app.call_back_proof(tests.tid('a'), tests.rid('a_contact'), 30), null, 'A1 a purchase alone is not the person''s request');
select is(app.call_back_proof(tests.tid('a'), tests.rid('a_contact'), 7), null, 'A2 in any window');
alter table public.orders disable trigger user;
update public.orders set state = 'in_preparation' where id = tests.rid('a_order');
alter table public.orders enable trigger user;
select is(app.call_back_proof(tests.tid('a'), tests.rid('a_contact'), 30), null, 'A3 nor an order already in work');
-- B. an enquiry the person made stays a proof, with or without a purchase
update public.leads set source = 'website_form', created_at = now() - interval '2 days' where id = tests.rid('a_lead');
select is(app.call_back_proof(tests.tid('a'), tests.rid('a_contact'), 30) ->> 'source', 'website_form', 'B1 the enquiry is the proof');
select is(app.call_back_proof(tests.tid('a'), tests.rid('a_contact'), 30) ->> 'ref', null, 'B2 and no order is named');
-- C. the prospect rule is as before: a recent buyer is not a stranger
select is(app.contact_bought_lately(tests.tid('a'), tests.rid('a_contact')), true, 'C1 a recent buyer is known as one');
select is(app.contact_bought_lately(tests.tid('b'), tests.rid('a_contact')), false, 'C2 only in their own workspace');
alter table public.orders disable trigger user;
update public.orders set updated_at = now() - interval '31 days' where id = tests.rid('a_order');
alter table public.orders enable trigger user;
select is(app.contact_bought_lately(tests.tid('a'), tests.rid('a_contact')), false, 'C3 not after 30 days');
select is(has_function_privilege('authenticated', 'app.contact_bought_lately(uuid, uuid)', 'execute'), false, 'C4 no member can ask it directly');
select * from finish();
rollback;
