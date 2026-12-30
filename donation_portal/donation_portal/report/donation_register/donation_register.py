import frappe
from frappe import _
from frappe.utils import flt

from donation_portal.utils import get_settings


def execute(filters=None):
	filters = frappe._dict(filters or {})
	conditions = {}
	if filters.trust:
		conditions["trust"] = filters.trust
	if filters.from_date and filters.to_date:
		conditions["donation_date"] = ["between", [filters.from_date, filters.to_date]]

	donations = frappe.get_list(
		"Donation",
		filters=conditions,
		fields=["name", "donation_date", "trust", "donor_name", "payment", "amount", "receipt_no", "is_80g"],
		order_by="donation_date desc, name desc",
		limit=0,
	)
	payments = {
		p.name: p
		for p in frappe.get_list(
			"Donation Payment",
			filters={"name": ["in", list({d.payment for d in donations}) or [""]]},
			fields=["name", "mode", "source", "receipt_status"],
			limit=0,
		)
	}
	rate = flt(get_settings().fee_percent) / 100
	totals = {}
	for row in donations:
		payment = payments.get(row.payment) or frappe._dict()
		row.mode, row.receipt_status = payment.mode, payment.receipt_status
		row.fee = flt(row.amount * rate, 2) if payment.source == "Online" else 0
		totals[row.trust] = totals.get(row.trust, 0) + row.amount

	chart = {
		"data": {"labels": list(totals), "datasets": [{"name": _("Donations"), "values": list(totals.values())}]},
		"type": "bar",
		"fieldtype": "Currency",
		"options": "INR",
	}
	return get_columns(), donations, None, chart if totals else None


def get_columns():
	def column(fieldname, label, fieldtype, width, options=None):
		return {"fieldname": fieldname, "label": label, "fieldtype": fieldtype, "width": width, "options": options}

	return [
		column("donation_date", _("Date"), "Date", 105),
		column("trust", _("Trust"), "Link", 190, "Donation Trust"),
		column("donor_name", _("Donor"), "Data", 160),
		column("amount", _("Amount"), "Currency", 120, "INR"),
		column("fee", _("Estimated Fee"), "Currency", 120, "INR"),
		column("mode", _("Payment Mode"), "Data", 120),
		column("receipt_status", _("Receipt"), "Data", 100),
		column("receipt_no", _("Receipt Number"), "Data", 150),
		column("is_80g", _("80G"), "Check", 60),
		column("payment", _("Payment"), "Link", 150, "Donation Payment"),
	]
