import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from donation_portal.payments import get_receipt_pdf, mark_paid, queue_emails
from donation_portal.utils import inr

ONLINE_MODES = ("Demo", "Razorpay")
SYSTEM_FIELDS = ("status", "receipt_status", "source", "is_test", "order_id", "payment_id", "access_key")


class DonationPayment(Document):
	def before_insert(self):
		self.access_key = frappe.generate_hash(length=40)
		if not self.flags.by_system:
			self.source, self.status, self.receipt_status, self.is_test = "Offline", "Pending", "Not Due", 0
			self.order_id = self.payment_id = self.hold_reason = None

	def validate(self):
		if not self.flags.by_system:
			self.validate_staff_entry()
		for row in self.items:
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: enter an amount above zero.").format(row.idx))
			if self.status != "Paid":
				row.purpose_name, row.trust = frappe.db.get_value(
					"Donation Purpose", row.purpose, ["purpose_name", "trust"]
				)
		self.total = flt(sum(flt(d.amount) for d in self.items), 2)

	def validate_staff_entry(self):
		before = self.get_doc_before_save()
		if before:
			if any((before.get(f) or None) != (self.get(f) or None) for f in SYSTEM_FIELDS):
				frappe.throw(_("Payment and receipt status are set by the system."))
			if before.status == "Paid" and self.has_changed_basket(before):
				frappe.throw(_("A paid donation cannot be changed. You can still edit the remarks."))
		if self.source == "Offline":
			if self.mode in ONLINE_MODES:
				frappe.throw(_("Choose Bank Transfer, Cheque or Cash for an offline donation."))
			if frappe.db.get_value("Donor", self.donor, "passport_type") == "Foreign":
				frappe.throw(_("Donations from foreign passport holders cannot be recorded here."))
			if self.status != "Paid":
				self.copy_donor_details()

	def has_changed_basket(self, before):
		def key(doc):
			return (
				doc.donor,
				doc.mode,
				str(doc.payment_date),
				[(d.purpose, d.trust, flt(d.amount)) for d in doc.items],
			)

		return key(before) != key(self)

	def set_donor_details(self, data):
		place = " ".join(filter(None, [data.get("city"), data.get("pincode")]))
		self.donor_name = data.get("donor_name")
		self.email = data.get("email")
		self.mobile = data.get("mobile")
		self.pan = data.get("pan")
		self.address = ", ".join(filter(None, [data.get("address_line"), place, data.get("state")]))

	def copy_donor_details(self):
		self.set_donor_details(frappe.get_doc("Donor", self.donor).as_dict())

	def on_trash(self):
		if self.status == "Paid":
			frappe.throw(_("A paid donation cannot be deleted."))

	@frappe.whitelist()
	def record_offline_payment(self):
		self.check_permission("write")
		if self.source != "Offline" or self.status == "Paid":
			frappe.throw(_("This payment cannot be marked as received."))
		if not self.reference_no and self.mode != "Cash":
			frappe.throw(_("Enter the bank or cheque reference number first."))
		return mark_paid(self.name).receipt_status

	@frappe.whitelist()
	def resend_email(self):
		self.check_permission("write")
		if self.status != "Paid":
			frappe.throw(_("This donation has not been paid."))
		queue_emails(self.name, staff=False)


@frappe.whitelist(methods=["GET"])
def staff_receipt(name: str):
	payment = frappe.get_doc("Donation Payment", name)
	payment.check_permission("read")
	# The receipt shows the PAN, which only managers may see.
	if not {"Donation Manager", "System Manager"} & set(frappe.get_roles()):
		raise frappe.PermissionError
	frappe.local.response.filename = f"Receipt {name}.pdf"
	frappe.local.response.filecontent = get_receipt_pdf(payment)
	frappe.local.response.type = "pdf"
