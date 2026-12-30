# Donation Portal

A prototype donation portal for non-profit organisations, built for Frappe and ERPNext version 16.

A donor picks causes from several trusts, pays once, and gets a receipt with a section for each trust.

**This is a prototype.** Use invented donors and PANs only. It refuses live Razorpay keys and moves no money between trusts.

## First steps after installing

1. Open **Donation Portal > Settings** and click **Add Sample Trusts**.
2. Open `/donations` on your site and make a donation. In Demo mode you choose whether the payment succeeds.
3. For staff, give users the role **Donation Manager** (everything) or **Donation Viewer** (no PAN, no donor records).
4. To send emails, add an outgoing Email Account in ERPNext. Donations still work without one.

## Razorpay test payments

In Settings, choose **Razorpay Test** and enter a test key ID and secret.
Point a Razorpay webhook for `payment.captured` at:

`https://YOUR-SITE/api/method/donation_portal.api.razorpay_webhook`

Put the same webhook secret in Settings.

## Rules built in

- Foreign passport holders cannot pay. They send an enquiry instead.
- A gift above Rs 1,00,000 to one trust needs a PAN scan. Without it the payment goes through, but the receipt is withheld until staff accept a scan on the donor record.
- A paid donation cannot be edited or deleted.

## Records

- **Donation Payment**: one for each payment, with the basket of purposes
- **Donation**: one for each trust in that payment, with its own receipt number
- **Donor**, **Donation Trust**, **Donation Purpose**, **Donation Interest** (foreign donor enquiries)

## Tests

`bench --site YOUR-TEST-SITE run-tests --app donation_portal`
