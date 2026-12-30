frappe.ui.form.on("Donor", {
	refresh(frm) {
		if (frm.is_new() || !frm.fields_dict.pan || !frm.perm[1]?.write) return;
		const set = (values) => frm.set_value(values).then(() => frm.save());

		if (frm.doc.pan_scan && frm.doc.pan_scan_status !== "Accepted") {
			frm.add_custom_button(__("Accept Scan"), () => set({ pan_scan_status: "Accepted" }), __("PAN"));
		}
		if (frm.doc.pan_scan && frm.doc.pan_scan_status !== "Rejected") {
			frm.add_custom_button(__("Reject Scan"), () => set({ pan_scan_status: "Rejected" }), __("PAN"));
		}
		if (frm.doc.pan && frm.doc.pan_status !== "Verified") {
			frm.add_custom_button(__("Mark PAN Verified"), () => set({ pan_status: "Verified" }), __("PAN"));
		}
		if (frm.doc.pan && frm.doc.pan_status !== "Failed") {
			frm.add_custom_button(__("Mark PAN Failed"), () => set({ pan_status: "Failed" }), __("PAN"));
		}
	},
});
