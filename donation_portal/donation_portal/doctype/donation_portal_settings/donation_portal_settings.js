frappe.ui.form.on("Donation Portal Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Open Donation Page"), () => window.open("/donations"));
		frm.add_custom_button(__("Add Sample Trusts"), () =>
			frappe
				.call(
					"donation_portal.donation_portal.doctype.donation_portal_settings.donation_portal_settings.load_sample_data"
				)
				.then((r) => frappe.msgprint(__("{0} sample trusts added.", [r.message])))
		);
	},
});
