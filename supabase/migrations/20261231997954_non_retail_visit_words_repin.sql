-- Non-retail visit words (10 Dec 2026). The previous migration adds a NEW version of four packs (a synced version is never edited): real estate, clinic and coaching version 3, digital products version 2. They differ from
-- the version before ONLY in the Telugu, Hindi and Kannada words for the visit (nav.item.visits, nav.tab.visits, word.visit, word.visits: "Site visits", "Appointments", "Counselling", "Calls"); the English words,
-- modules, fields and rules are the same. This moves the workspaces pinned to the version before to the new one, so those types stop showing the shop word for a visit. A business keeps the pack it chose: only the
-- version moves.
update packs.workspace_pack w
   set pack_version = case w.pack_code when 'digital_products' then 2 else 3 end
 where ((w.pack_code in ('real_estate', 'clinic', 'coaching') and w.pack_version = 2) or (w.pack_code = 'digital_products' and w.pack_version = 1))
   and exists (select 1 from packs.pack_versions v where v.code = w.pack_code and v.version = case w.pack_code when 'digital_products' then 2 else 3 end);
