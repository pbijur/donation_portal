"""What happens to a donation once money is (or is not) received."""

import frappe
from frappe import _
from frappe.model.naming import make_autoname
from frappe.utils import cint, flt, today

from donation_portal.utils import get_settings, inr, split_lines, totals_by_trust


def get_hold_reason(payment, late=False):
	"""Return why the receipt must wait, or None.

	late: the receipt is already on hold, so a scan now needs a staff member to accept it.
	"""
	settings = get_settings()
	donor = frappe.db.get_value("Donor", payment.donor, ["pan", "pan_status", "pan_scan_status"], as_dict=True)

	if not donor.pan:
		return _("The donor's PAN is missing.")
	if donor.pan_status == "Failed":
		return _("The PAN could not be verified.")
	if cint(settings.hold_until_verified) and donor.pan_status != "Verified":
		return _("The PAN is waiting to be verified.")

	limit = flt(settings.pan_scan_limit)
	if limit and any(amount > limit for amount in totals_by_trust(payment.items).values()):
		if donor.pan_scan_status == "Rejected":
			return _("The PAN scan was not accepted. A new scan is needed.")
		if donor.pan_scan_status == "Received" and late:
			return _("The PAN scan has been received and is waiting to be checked.")
		if donor.pan_scan_status not in ("Received", "Accepted"):
			return _("A PAN scan is needed because the gift to one trust is above {0}.").format(inr(limit))
	return None


def lock_payment(name):
	frappe.db.get_value("Donation Payment", name, "name", for_update=True)
	return frappe.get_doc("Donation Payment", name)


def save_payment(payment):
	payment.flags.by_system = True
	payment.save(ignore_permissions=True)


def mark_paid(name, payment_id=None):
	"""Record the payment once, however many times the gateway reports it."""
	payment = lock_payment(name)
	if payment.status == "Paid":
		return payment

	payment.status = "Paid"
	payment.payment_date = payment.payment_date or today()
	payment.failure_reason = None
	if payment_id:
		payment.payment_id = payment_id

	for trust in totals_by_trust(payment.items):
		rows = [d for d in payment.items if d.trust == trust]
		frappe.get_doc(
			{
				"doctype": "Donation",
				"trust": trust,
				"donor": payment.donor,
				"donor_name": payment.donor_name,
				"payment": payment.name,
				"amount": sum(flt(d.amount) for d in rows),
				"donation_date": payment.payment_date,
				"is_80g": frappe.db.get_value("Donation Trust", trust, "is_80g"),
				"is_test": payment.is_test,
				"transfer_status": "Calculated Only" if payment.source == "Online" else "Not Applicable",
				"items": [
					{"purpose": d.purpose, "purpose_name": d.purpose_name, "trust": d.trust, "amount": d.amount}
					for d in rows
				],
			}
		).insert(ignore_permissions=True)

	reason = get_hold_reason(payment)
	if reason:
		payment.receipt_status = "Withheld"
		payment.hold_reason = reason
	else:
		issue_receipts(payment)
	save_payment(payment)
	queue_emails(payment.name)
	return payment


def mark_failed(name, reason=None):
	payment = lock_payment(name)
	if payment.status != "Paid":
		payment.status = "Failed"
		payment.failure_reason = (reason or _("The payment was not completed."))[:140]
		save_payment(payment)
	return payment


def issue_receipts(payment):
	for donation in frappe.get_all("Donation", {"payment": payment.name}, ["name", "trust", "receipt_no"]):
		if donation.receipt_no:
			continue
		prefix = frappe.db.get_value("Donation Trust", donation.trust, "receipt_prefix")
		frappe.db.set_value(
			"Donation",
			donation.name,
			{"receipt_no": make_autoname(f"{prefix}-.YYYY.-.#####"), "receipt_date": today()},
		)
	payment.receipt_status = "Issued"
	payment.hold_reason = None


def release_receipts(donor):
	"""Issue any withheld receipts of a donor whose identity checks are now complete."""
	issued = []
	for name in frappe.get_all(
		"Donation Payment", {"donor": donor, "status": "Paid", "receipt_status": "Withheld"}, pluck="name"
	):
		payment = lock_payment(name)
		if payment.receipt_status != "Withheld":
			continue
		reason = get_hold_reason(payment, late=True)
		if reason:
			if reason != payment.hold_reason:
				payment.hold_reason = reason
				save_payment(payment)
			continue
		payment.copy_donor_details()
		issue_receipts(payment)
		save_payment(payment)
		queue_emails(name, staff=False)
		issued.append(name)
	return issued


def queue_emails(name, staff=True):
	frappe.enqueue(
		"donation_portal.payments.send_emails",
		queue="short",
		enqueue_after_commit=True,
		now=frappe.in_test,
		name=name,
		staff=staff,
	)


def send_emails(name, staff=True):
	payment = frappe.get_doc("Donation Payment", name)
	settings = get_settings()
	donations = frappe.get_all("Donation", {"payment": name}, ["trust", "amount", "receipt_no"], order_by="name")
	args = {
		"payment": payment,
		"settings": settings,
		"donations": donations,
		"inr": inr,
		"status_url": frappe.utils.get_url(f"/donation-status?key={payment.access_key}"),
		"desk_url": frappe.utils.get_url(payment.get_url()),
	}
	issued = payment.receipt_status == "Issued"
	attachments = [{"fname": f"Receipt {name}.pdf", "fcontent": get_receipt_pdf(payment)}] if issued else None
	send(
		[payment.email],
		_("Your donation receipt") if issued else _("Your donation has been received"),
		"donation_received",
		args,
		attachments,
	)
	recipients = split_lines(settings.staff_emails)
	if staff and recipients:
		send(recipients, _("New donation: {0} from {1}").format(inr(payment.total), payment.donor_name), "donation_staff", args)


def send(recipients, subject, template, args, attachments=None):
	"""A missing email account must never undo a donation, so problems are logged instead."""
	try:
		frappe.sendmail(
			recipients=recipients,
			subject=subject,
			template=template,
			args=args,
			attachments=attachments,
			reference_doctype=args.get("payment") and "Donation Payment",
			reference_name=args.get("payment") and args["payment"].name,
		)
	except Exception:
		frappe.clear_messages()
		frappe.log_error(title="Donation Portal: email not sent")


def get_receipt_html(payment):
	donations = [
		frappe.get_doc("Donation", d)
		for d in frappe.get_all("Donation", {"payment": payment.name}, pluck="name", order_by="name")
	]
	return frappe.render_template(
		"donation_portal/templates/receipt.html",
		{
			"payment": payment,
			"settings": get_settings(),
			"donations": donations,
			"trusts": {d.trust: frappe.get_doc("Donation Trust", d.trust) for d in donations},
			"inr": inr,
		},
	)


def get_receipt_pdf(payment):
	from frappe.utils.pdf import get_pdf

	if payment.receipt_status != "Issued":
		frappe.throw(_("The receipt has not been issued yet."))
	return get_pdf(get_receipt_html(payment), {"page-size": "A4"})
