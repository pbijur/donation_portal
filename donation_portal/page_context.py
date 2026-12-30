import frappe

from donation_portal.utils import get_catalogue, get_settings, inr


def base(context, title):
	settings = get_settings()
	context.no_cache = 1
	context.show_sidebar = False
	context.no_breadcrumbs = True
	context.title = title
	context.settings = settings
	context.accent = settings.accent_color or "#6b2d5c"
	context.inr = inr
	context.catalogue = get_catalogue()
	context.asset_version = frappe.get_attr("donation_portal.__version__")
	return context
