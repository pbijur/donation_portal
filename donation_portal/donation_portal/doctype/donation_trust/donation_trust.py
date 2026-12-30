import re

import frappe
from frappe import _
from frappe.model.document import Document


class DonationTrust(Document):
	def validate(self):
		self.receipt_prefix = (self.receipt_prefix or "").strip().upper()
		if not re.match(r"^[A-Z0-9]{2,8}$", self.receipt_prefix):
			frappe.throw(_("The receipt prefix must be 2 to 8 letters or digits."))
