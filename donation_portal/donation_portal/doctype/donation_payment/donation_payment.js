frappe.ui.form.on("Donation Payment", {
	setup(frm) {
		frm.set_query("purpose", "items", () => ({ filters: { active: 1 } }));
		frm.set_query("donor", () => ({ filters: { passport_type: "Indian" } }));
		frm.set_df_property("mode", "options", ["Bank Transfer", "Cheque", "Cash"]);
	},
	refresh(frm) {
		if (frm.doc.source === "Online") {
			frm.set_df_property("mode", "options", ["Demo", "Razorpay"]);
		}
		if (frm.is_new()) return;

		if (frm.doc.source === "Offline" && frm.doc.status !== "Paid" && !frm.is_dirty()) {
			frm.add_custom_button(__("Payment Received"), () =>
				frappe.confirm(
					__("Record {0} as received? The donation cannot be changed afterwards.", [
						format_currency(frm.doc.total, "INR"),
					]),
					() => frm.call("record_offline_payment").then(() => frm.reload_doc())
				)
			).addClass("btn-primary");
		}
		if (frm.doc.status === "Paid") {
			frm.disable_form && frm.set_df_property("items", "read_only", 1);
			frm.add_custom_button(__("Donations by Trust"), () =>
				frappe.set_route("List", "Donation", { payment: frm.doc.name })
			);
			frm.add_custom_button(__("Email Donor Again"), () =>
				frm.call("resend_email").then(() => frappe.show_alert(__("Email queued")))
			);
		}
		if (frm.doc.receipt_status === "Issued") {
			frm.add_custom_button(__("Download Receipt"), () =>
				window.open(
					"/api/method/donation_portal.donation_portal.doctype.donation_payment.donation_payment.staff_receipt?name=" +
						encodeURIComponent(frm.doc.name)
				)
			);
		}
		if (frm.doc.receipt_status === "Withheld") {
			frm.set_intro(frappe.utils.escape_html(frm.doc.hold_reason || ""), "orange");
			frm.add_custom_button(__("Check Donor"), () =>
				frappe.set_route("Form", "Donor", frm.doc.donor)
			).addClass("btn-primary");
		}
	},
});
