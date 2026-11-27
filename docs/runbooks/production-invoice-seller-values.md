# Production release checklist: the seller's invoice values (27 Nov 2026)

**Status: entered on STAGING only.** Production is written at the release, with the owner's explicit OK for this exact statement (the checklist item below), never before. These are the values printed on every invoice and receipt; they come from the owner's GST registration certificate (REG-06, issued 22 Oct 2026, regular, proprietorship) and his Udyam certificate. Nothing else from those documents (no bank detail, no personal e-mail) is stored anywhere.

| Setting (`pricing.settings`) | Value | Note |
|---|---|---|
| `seller_name` | `Sodanapalli Gowtham Reddy (Proprietorship)` | the legal name must appear (GST rules); the page heading and logo say "Stack19" (the trade name) |
| `seller_gstin` | `37DVWPR5880P1Z0` | valid from 22 Oct 2026: no tax invoice may be dated earlier |
| `seller_state_code` | `37` (Andhra Pradesh) | also the first two digits of the GSTIN |
| `seller_address` | Flat 5-216, Swathi Enclave, Gourav Residencies, Alamur Road, Rudrampeta, Ananthapuramu, Andhra Pradesh 515001 | the address on the GST certificate, not the Udyam spelling |
| `seller_email` | `support@stack19.com` | |
| `seller_sac` | `998319` (other IT services) | **TO CONFIRM WITH THE OWNER'S ACCOUNTANT before production** (NIC 62099 is consistent with it) |
| `seller_udyam` | `UDYAM-AP-01-0147467` | optional; printed "Udyam Registration No. ..." under the GSTIN |
| `seller_pan` | unset | the owner's choice; it is part of the GSTIN anyway |
| `no_gstin_document` | `draft` (unused: he is registered) | |

Tax split (decided 27 Nov 2026): the seller's state is 37. A buyer in Andhra Pradesh (GSTIN starting 37, else the billing state 37) pays **CGST 9 % + SGST 9 %**; a buyer in any other state **IGST 18 %**. A buyer whose state is not known yet is taken to be in the seller's state (CGST + SGST): that is the statutory fallback for a B2C supply when the recipient's location is not available, and the same 18 % in total; the page then leaves "Place of supply" out (it is null) until the billing state is entered.

## At the release (owner's OK for this exact statement, run as the database owner on PRODUCTION)
```sql
update pricing.settings set
  seller_name = 'Sodanapalli Gowtham Reddy (Proprietorship)', seller_gstin = '37DVWPR5880P1Z0', seller_state_code = '37',
  seller_address = E'Flat 5-216, Swathi Enclave, Gourav Residencies, Alamur Road,\nRudrampeta, Ananthapuramu, Andhra Pradesh 515001',
  seller_email = 'support@stack19.com', seller_sac = '998319', seller_udyam = 'UDYAM-AP-01-0147467';
```
- [ ] SAC 998319 confirmed with the accountant (else change `seller_sac` in the statement)
- [ ] Migrations 20261231992793 and 20261231992796 (invoice, receipt, Udyam) are in the release
- [ ] `RECEIPT_EMAIL=true` declared for production API and worker together with the payment go-live, and `PUBLIC_WEB_BASE_URL` set (https)
- [ ] The payment provider is LIVE and `BILLING_PROVIDER` is set; the closed-billing guard stays on until then
