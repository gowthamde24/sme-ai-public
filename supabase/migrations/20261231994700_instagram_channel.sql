-- Instagram DMs (docs/contracts/instagram-dm.md): an enquiry can arrive on Instagram. Alone in its file: PostgreSQL does not let a new enum value be used in the transaction that adds it.
alter type public.enquiry_channel add value if not exists 'instagram';
