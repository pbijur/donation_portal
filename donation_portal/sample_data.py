"""Invented trusts and purposes for demonstrations. None of these is a real organisation."""

import frappe

SAMPLE = [
	{
		"trust_name": "Sample Education Trust",
		"receipt_prefix": "EDU",
		"is_80g": 1,
		"approval_no": "SAMPLE-80G-001",
		"description": "Schooling and scholarships for children from rural families.",
		"purposes": [
			("Scholarships", 5000, "Fees and books for one student for a term."),
			("School Meals", 1500, "A daily midday meal for one child for a month."),
			("Library Books", 1000, "New books for village school libraries."),
		],
	},
	{
		"trust_name": "Sample Health Trust",
		"receipt_prefix": "HLT",
		"is_80g": 1,
		"approval_no": "SAMPLE-80G-002",
		"description": "Free clinics and medicines in remote villages.",
		"purposes": [
			("Mobile Clinic", 3000, "One day of doctors, nurses and medicines on the road."),
			("Eye Camps", 2500, "A cataract operation for one person."),
		],
	},
	{
		"trust_name": "Sample Heritage Trust",
		"receipt_prefix": "HER",
		"is_80g": 0,
		"description": "Care of old buildings, music and manuscripts.",
		"purposes": [
			("Building Repairs", 2000, "Stone, lime and skilled work for restoration."),
			("Festivals and Music", 1100, "Support for performers and community events."),
		],
	},
]


def create():
	added = 0
	for order, row in enumerate(SAMPLE, start=1):
		if frappe.db.exists("Donation Trust", row["trust_name"]) or frappe.db.exists(
			"Donation Trust", {"receipt_prefix": row["receipt_prefix"]}
		):
			continue
		values = {k: v for k, v in row.items() if k != "purposes"}
		frappe.get_doc({"doctype": "Donation Trust", "sort_order": order, **values}).insert()
		for position, (name, amount, description) in enumerate(row["purposes"], start=1):
			frappe.get_doc(
				{
					"doctype": "Donation Purpose",
					"purpose_name": name,
					"trust": row["trust_name"],
					"suggested_amount": amount,
					"description": description,
					"sort_order": position,
				}
			).insert()
		added += 1
	return added
