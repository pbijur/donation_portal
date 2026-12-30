import frappe
from frappe import _
from frappe.utils import flt

from donation_portal.page_context import base


def get_context(context):
	base(context, _("Make a donation"))
	if not context.catalogue:
		frappe.local.flags.redirect_location = "/donations"
		raise frappe.Redirect
	context.config = {
		"minimum": flt(context.settings.min_amount),
		"scan_limit": flt(context.settings.pan_scan_limit),
		"trusts": [{"name": t.name, "is_80g": t.is_80g} for t in context.catalogue],
	}
