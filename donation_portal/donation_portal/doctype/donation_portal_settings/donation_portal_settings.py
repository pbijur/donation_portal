import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import validate_email_address

from donation_portal.utils import split_lines


class DonationPortalSettings(Document):
	def validate(self):
		for field in ("staff_emails", "facilitation_emails"):
			for email in split_lines(self.get(field)):
				validate_email_address(email, throw=True)
		if self.accent_color and not re.match(r"^#[0-9A-Fa-f]{6}$", self.accent_color):
			frappe.throw(_("Choose the accent colour as a hex value such as #6b2d5c."))
		if self.razorpay_key_id and not self.razorpay_key_id.strip().startswith("rzp_test_"):
			frappe.throw(_("Only Razorpay test keys (rzp_test_...) can be used in this prototype."))
		if self.payment_mode == "Razorpay Test" and not (self.razorpay_key_id and self.razorpay_key_secret):
			frappe.throw(_("Enter the Razorpay test key ID and secret first."))


@frappe.whitelist(methods=["POST"])
def load_sample_data():
	frappe.only_for(("System Manager", "Donation Manager"))
	from donation_portal.sample_data import create

	return create()
