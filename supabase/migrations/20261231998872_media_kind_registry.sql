-- 998871 added public.enquiries.media_kind without its registry comment. The column is a closed word ('image' / 'video', a CHECK list): SAFE (no personal data) and CLEAN-EXEMPT (no free
-- text can be written into it). The catalogue guards (06_catalog_guards: every text column of an audited table is classified PII or SAFE; every free-text column has a text_is_clean CHECK or a
-- documented CLEAN-EXEMPT) read this comment.
comment on column public.enquiries.media_kind is 'SAFE: a closed word, the customer''s WhatsApp message was a photo or a video (with or without a caption); null otherwise and for rows before 998871. CLEAN-EXEMPT: closed CHECK list';
