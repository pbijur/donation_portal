import frappe


def has_app_permission():
	return bool({"Donation Manager", "Donation Viewer", "System Manager"} & set(frappe.get_roles()))
