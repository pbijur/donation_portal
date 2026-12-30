import frappe


def after_install():
	for role in ("Donation Manager", "Donation Viewer"):
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)

	settings = frappe.get_doc("Donation Portal Settings")
	for field in settings.meta.fields:
		if field.default and not settings.get(field.fieldname):
			settings.set(field.fieldname, field.default)
	settings.save(ignore_permissions=True)
