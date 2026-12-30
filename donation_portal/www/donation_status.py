import frappe
from frappe import _

from donation_portal.page_context import base


def get_context(context):
	base(context, _("Your donation"))
	context.metatags = {"robots": "noindex"}
	key = frappe.form_dict.get("key")
	name = key and frappe.db.get_value("Donation Payment", {"access_key": str(key)}, "name")
	context.payment = frappe.get_doc("Donation Payment", name) if name else None
	if not name:
		context.http_status_code = 404
		return
	context.key = context.payment.access_key
	context.donations = frappe.get_all(
		"Donation", {"payment": name}, ["trust", "amount", "receipt_no", "is_80g"], order_by="name"
	)
	context.scan_status = frappe.db.get_value("Donor", context.payment.donor, "pan_scan_status")
	context.wants_scan = (
		context.payment.receipt_status == "Withheld"
		and context.scan_status in ("Not Provided", "Rejected")
		and "scan" in (context.payment.hold_reason or "").lower()
	)
