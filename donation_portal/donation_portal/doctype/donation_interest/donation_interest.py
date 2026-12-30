from frappe.model.document import Document
from frappe.utils import flt


class DonationInterest(Document):
	def validate(self):
		self.total = flt(sum(flt(d.amount) for d in self.items), 2)
