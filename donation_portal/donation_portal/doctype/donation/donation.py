from frappe.model.document import Document


class Donation(Document):
	"""One gift to one trust. Created only when a Donation Payment is paid."""
