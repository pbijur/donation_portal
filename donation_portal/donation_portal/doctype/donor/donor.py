import frappe
from frappe.model.document import Document

from donation_portal.payments import release_receipts
from donation_portal.utils import clean_pan


class Donor(Document):
	def validate(self):
		self.email = (self.email or "").strip().lower()
		if self.pan:
			self.pan = clean_pan(self.pan)
		if not self.pan_scan:
			self.pan_scan_status = "Not Provided"
		elif self.pan_scan_status == "Not Provided":
			self.pan_scan_status = "Received"
		if not self.is_new() and self.has_value_changed("pan") and not self.has_value_changed("pan_status"):
			self.pan_status = "Format Only"

	def on_update(self):
		issued = release_receipts(self.name)
		if issued and frappe.session.user != "Guest":
			frappe.msgprint(frappe._("Receipt issued for {0}").format(", ".join(issued)), alert=True)
