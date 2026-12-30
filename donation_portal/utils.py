import re

import frappe
from frappe import _
from frappe.utils import cint, flt

# Five letters, four digits, one letter. The fourth letter is the holder type.
PAN_PATTERN = re.compile(r"^[A-Z]{3}[ABCFGHJLPT][A-Z][0-9]{4}[A-Z]$")
MAX_TOTAL = 100000000


def get_settings():
	return frappe.get_cached_doc("Donation Portal Settings")


def clean_pan(value):
	pan = re.sub(r"\s", "", str(value or "")).upper()
	if not PAN_PATTERN.match(pan):
		frappe.throw(_("Please check the PAN. It should look like ABCPD1234E."))
	return pan


def inr(amount):
	"""Format an amount with Indian digit grouping, e.g. 125000 becomes ₹1,25,000."""
	amount = flt(amount, 2)
	sign = "-" if amount < 0 else ""
	whole, paise = f"{abs(amount):.2f}".split(".")
	head, tail = whole[:-3], whole[-3:]
	groups = []
	while head:
		groups.insert(0, head[-2:])
		head = head[:-2]
	text = ",".join([*groups, tail])
	return f"{sign}₹{text}" + ("" if paise == "00" else f".{paise}")


def get_basket(rows, minimum=None):
	"""Turn [{purpose, amount}] from the browser into checked rows. Trusts come from the server."""
	rows = frappe.parse_json(rows) or []
	if not isinstance(rows, list) or len(rows) > 100:
		frappe.throw(_("The donation basket could not be read."))

	amounts = {}
	for row in rows:
		if not isinstance(row, dict):
			frappe.throw(_("The donation basket could not be read."))
		try:
			amount = round(float(row.get("amount") or 0), 2)
		except (TypeError, ValueError, OverflowError):
			frappe.throw(_("Please enter amounts as numbers."))
		if amount < 0 or amount != amount or amount > MAX_TOTAL:
			frappe.throw(_("Please check the amounts entered."))
		if amount:
			purpose = str(row.get("purpose") or "")
			amounts[purpose] = flt(amounts.get(purpose, 0) + amount, 2)

	if not amounts:
		frappe.throw(_("Please enter an amount for at least one purpose."))

	basket = []
	for name, amount in amounts.items():
		purpose = frappe.db.get_value(
			"Donation Purpose", name, ["name", "purpose_name", "trust", "active"], as_dict=True
		)
		if not (
			purpose and cint(purpose.active) and cint(frappe.db.get_value("Donation Trust", purpose.trust, "active"))
		):
			frappe.throw(_("One of the purposes is no longer available. Please reload the page."))
		if minimum and amount < flt(minimum):
			frappe.throw(_("The minimum for {0} is {1}.").format(purpose.purpose_name, inr(minimum)))
		basket.append(
			{
				"purpose": purpose.name,
				"purpose_name": purpose.purpose_name,
				"trust": purpose.trust,
				"amount": amount,
			}
		)
	if sum(d["amount"] for d in basket) > MAX_TOTAL:
		frappe.throw(_("For a gift of this size, please contact us directly."))
	return basket


def totals_by_trust(items):
	totals = {}
	for row in items:
		totals[row.get("trust")] = flt(totals.get(row.get("trust"), 0) + flt(row.get("amount")), 2)
	return totals


def split_lines(value):
	return [d.strip() for d in re.split(r"[\n,;]", value or "") if d.strip()]


def get_catalogue():
	"""Active trusts with their active purposes, in display order."""
	trusts = frappe.get_all(
		"Donation Trust",
		filters={"active": 1},
		fields=["name", "description", "is_80g"],
		order_by="sort_order asc, name asc",
	)
	purposes = frappe.get_all(
		"Donation Purpose",
		filters={"active": 1},
		fields=["name", "purpose_name", "trust", "description", "suggested_amount"],
		order_by="sort_order asc, name asc",
	)
	for trust in trusts:
		trust.purposes = [p for p in purposes if p.trust == trust.name]
	return [t for t in trusts if t.purposes]
