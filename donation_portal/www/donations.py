from frappe import _

from donation_portal.page_context import base


def get_context(context):
	base(context, _("Donate"))
