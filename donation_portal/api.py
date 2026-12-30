"""Everything the public pages call."""

import json
import re

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, validate_email_address

from donation_portal import razorpay
from donation_portal.payments import (
	get_receipt_pdf,
	lock_payment,
	mark_failed,
	mark_paid,
	release_receipts,
	save_payment,
	send,
)
from donation_portal.utils import clean_pan, get_basket, get_settings, inr, split_lines

HOUR = 60 * 60
MAX_SCAN = 5 * 1024 * 1024
SCAN_TYPES = {b"%PDF": "pdf", b"\xff\xd8\xff": "jpg", b"\x89PNG": "png"}


def text(data, field, label=None, limit=140):
	"""Read one plain-text field. A label makes it compulsory."""
	value = frappe.utils.strip_html(str(data.get(field) or "")).strip()[:limit]
	if label and not value:
		frappe.throw(_("Please enter your {0}.").format(label))
	return value


def read_contact(data):
	email = text(data, "email", _("email address")).lower()
	if not validate_email_address(email) or "," in email:
		frappe.throw(_("Please check the email address."))
	mobile = re.sub(r"[\s\-()]", "", text(data, "mobile", _("mobile number")))
	if not re.match(r"^\+?[0-9]{8,15}$", mobile):
		frappe.throw(_("Please check the mobile number."))
	return email, mobile


def read_scan():
	"""Return (extension, content) of an uploaded PAN scan, judged by content and not by name."""
	upload = frappe.request.files.get("pan_scan") if frappe.request else None
	if not upload:
		return None
	content = upload.stream.read(MAX_SCAN + 1)
	if len(content) > MAX_SCAN:
		frappe.throw(_("The PAN scan must be smaller than 5 MB."))
	for start, extension in SCAN_TYPES.items():
		if content.startswith(start):
			return extension, content
	frappe.throw(_("The PAN scan must be a PDF, JPG or PNG file."))


def attach_scan(donor, scan):
	if donor.pan_scan_status == "Accepted":
		return
	extension, content = scan
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"pan-{frappe.generate_hash(length=10)}.{extension}",
			"attached_to_doctype": "Donor",
			"attached_to_name": donor.name,
			"attached_to_field": "pan_scan",
			"is_private": 1,
			"content": content,
		}
	).insert(ignore_permissions=True)
	donor.pan_scan = file.file_url
	donor.pan_scan_status = "Received"
	donor.save(ignore_permissions=True)


def get_by_key(key):
	name = frappe.db.get_value("Donation Payment", {"access_key": str(key)}, "name") if key else None
	if not name:
		frappe.throw(_("This donation could not be found."), frappe.DoesNotExistError)
	return frappe.get_doc("Donation Payment", name)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=HOUR)
def create_donation(data: str):
	data = frappe.parse_json(data) or {}
	settings = get_settings()
	if data.get("passport_type") != "Indian":
		frappe.throw(_("Online donations are open to Indian passport holders only."))
	if not cint(data.get("consent")):
		frappe.throw(_("Please agree to be contacted if we need to check your details."))

	email, mobile = read_contact(data)
	pan = clean_pan(data.get("pan"))
	details = {
		"donor_name": text(data, "donor_name", _("full name")),
		"mobile": mobile,
		"address_line": text(data, "address_line", _("address"), 300),
		"city": text(data, "city", _("city")),
		"state": text(data, "state", _("state")),
		"pincode": text(data, "pincode", _("PIN code"), 10),
	}
	if not re.match(r"^[1-9][0-9]{5}$", details["pincode"]):
		frappe.throw(_("Please check the PIN code. It has six digits."))
	basket = get_basket(data.get("items"), settings.min_amount)
	scan = read_scan()

	# A guest never changes or sees an existing donor's details. The payment keeps what was typed.
	name = frappe.db.get_value("Donor", {"email": email, "pan": pan}, "name")
	if name:
		donor = frappe.get_doc("Donor", name)
	else:
		donor = frappe.get_doc(
			{"doctype": "Donor", "email": email, "pan": pan, "passport_type": "Indian", **details}
		).insert(ignore_permissions=True)
	if scan:
		attach_scan(donor, scan)

	payment = frappe.get_doc(
		{
			"doctype": "Donation Payment",
			"donor": donor.name,
			"source": "Online",
			"mode": "Demo" if settings.payment_mode == "Demo" else "Razorpay",
			"is_test": 1,
			"consent": 1,
			"items": basket,
		}
	)
	payment.set_donor_details({**details, "email": email, "pan": pan})
	payment.flags.by_system = True
	payment.insert(ignore_permissions=True)
	return {"key": payment.access_key}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=HOUR)
def start_payment(key: str):
	payment = lock_payment(get_by_key(key).name)
	if payment.status == "Paid":
		return {"mode": "Paid"}
	if payment.source != "Online":
		frappe.throw(_("This donation cannot be paid online."))
	if payment.mode == "Demo":
		return {"mode": "Demo", "amount": inr(payment.total)}

	key_id = razorpay.get_keys()[0]
	if not payment.order_id:
		payment.order_id = razorpay.create_order(payment)["id"]
		save_payment(payment)
	return {
		"mode": "Razorpay",
		"options": {
			"key": key_id,
			"order_id": payment.order_id,
			"amount": round(payment.total * 100),
			"currency": "INR",
			"name": get_settings().organisation_name,
			"description": _("Donation {0}").format(payment.name),
			"prefill": {"name": payment.donor_name, "email": payment.email, "contact": payment.mobile},
		},
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=HOUR)
def finish_demo(key: str, success: str | int):
	payment = get_by_key(key)
	if payment.mode != "Demo" or get_settings().payment_mode != "Demo":
		frappe.throw(_("Demo payments are switched off."))
	if cint(success):
		payment = mark_paid(payment.name, f"demo_{frappe.generate_hash(length=12)}")
	else:
		payment = mark_failed(payment.name, _("Demo payment set to fail."))
	return {"status": payment.status}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=HOUR)
def finish_razorpay(key: str, razorpay_payment_id: str, razorpay_signature: str):
	payment = get_by_key(key)
	if not payment.order_id or not re.match(r"^pay_[A-Za-z0-9]+$", razorpay_payment_id):
		frappe.throw(_("The payment could not be confirmed."))
	message = f"{payment.order_id}|{razorpay_payment_id}"
	if not razorpay.signature_ok(message, razorpay_signature, razorpay.get_keys()[1]):
		frappe.throw(_("The payment could not be confirmed."))
	if razorpay.confirm_captured(payment, razorpay_payment_id):
		payment = mark_paid(payment.name, razorpay_payment_id)
	return {"status": payment.status}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=HOUR)
def report_failure(key: str):
	return {"status": mark_failed(get_by_key(key).name).status}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def razorpay_webhook():
	"""Razorpay calls this directly, so a donor who closes the browser is still recorded."""
	secret = get_settings().get_password("razorpay_webhook_secret", raise_exception=False)
	body = frappe.request.get_data()
	if not secret or not razorpay.signature_ok(body, frappe.get_request_header("X-Razorpay-Signature"), secret):
		frappe.throw(_("Invalid signature"), frappe.PermissionError)

	event = json.loads(body)
	if event.get("event") == "payment.captured":
		entity = event["payload"]["payment"]["entity"]
		payment = entity.get("order_id") and frappe.db.get_value(
			"Donation Payment", {"order_id": entity["order_id"]}, ["name", "total"], as_dict=True
		)
		if payment and entity.get("amount") == round(payment.total * 100) and entity.get("currency") == "INR":
			mark_paid(payment.name, entity["id"])
	return "ok"


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=HOUR)
def upload_scan(key: str):
	payment = get_by_key(key)
	if payment.status != "Paid" or payment.receipt_status != "Withheld":
		frappe.throw(_("A PAN scan is not needed for this donation."))
	scan = read_scan()
	if not scan:
		frappe.throw(_("Please choose a file."))
	attach_scan(frappe.get_doc("Donor", payment.donor), scan)
	return {"status": "Received"}


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=60, seconds=HOUR)
def download_receipt(key: str):
	payment = get_by_key(key)
	frappe.local.response.filename = f"Receipt {payment.name}.pdf"
	frappe.local.response.filecontent = get_receipt_pdf(payment)
	frappe.local.response.type = "pdf"


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=HOUR)
def submit_interest(data: str):
	data = frappe.parse_json(data) or {}
	email, mobile = read_contact(data)
	doc = frappe.get_doc(
		{
			"doctype": "Donation Interest",
			"full_name": text(data, "donor_name", _("full name")),
			"email": email,
			"mobile": mobile,
			"country": text(data, "country", _("passport country")),
			"address": text(data, "address_line", limit=300),
			"message": text(data, "message", limit=1000),
			"items": get_basket(data.get("items")),
		}
	).insert(ignore_permissions=True)

	recipients = split_lines(get_settings().facilitation_emails)
	if recipients:
		args = {"interest": doc, "inr": inr, "desk_url": frappe.utils.get_url(doc.get_url())}
		send(recipients, _("Foreign donor enquiry from {0}").format(doc.full_name), "donation_interest", args)
	return {"reference": doc.name}
