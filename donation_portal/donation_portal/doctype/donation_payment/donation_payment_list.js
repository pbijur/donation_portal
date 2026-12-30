frappe.listview_settings["Donation Payment"] = {
	add_fields: ["status", "receipt_status"],
	get_indicator(doc) {
		if (doc.status === "Paid" && doc.receipt_status === "Withheld") {
			return [__("Receipt Withheld"), "orange", "receipt_status,=,Withheld"];
		}
		const colour = { Pending: "gray", Paid: "green", Failed: "red" }[doc.status];
		return [__(doc.status), colour, "status,=," + doc.status];
	},
};
