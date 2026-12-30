import hashlib
import hmac
import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from donation_portal import api, payments, razorpay, sample_data
from donation_portal.donation_portal.doctype.donation_payment.donation_payment import staff_receipt
from donation_portal.donation_portal.report.donation_register.donation_register import execute as register
from donation_portal.utils import clean_pan, get_basket, inr


class TestDonations(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		sample_data.create()
		self.settings = frappe.get_doc("Donation Portal Settings")
		self.settings.update(
			{
				"payment_mode": "Demo",
				"min_amount": 100,
				"pan_scan_limit": 100000,
				"hold_until_verified": 0,
				"razorpay_key_id": "rzp_test_abc",
				"razorpay_key_secret": "secret",
				"razorpay_webhook_secret": "hook",
				"staff_emails": "staff@example.com",
			}
		)
		self.settings.save()
		self.purposes = {
			d.purpose_name: d.name for d in frappe.get_all("Donation Purpose", fields=["name", "purpose_name"])
		}

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def donate(self, amounts=None, scan=None, **changes):
		amounts = amounts or {"Scholarships": 5000, "School Meals": 1500, "Eye Camps": 2500}
		data = {
			"passport_type": "Indian",
			"donor_name": "Test Donor",
			"email": "donor@example.com",
			"mobile": "+91 98765 43210",
			"pan": "abcpd1234e",
			"address_line": "1 Sample Street",
			"city": "Bengaluru",
			"state": "Karnataka",
			"pincode": "560001",
			"consent": 1,
			"items": [{"purpose": self.purposes[k], "amount": v} for k, v in amounts.items()],
			**changes,
		}
		frappe.set_user("Guest")
		with patch("donation_portal.api.read_scan", return_value=scan):
			key = api.create_donation(json.dumps(data))["key"]
		return api.get_by_key(key)

	def pay(self, payment, success=1):
		api.finish_demo(payment.access_key, success)
		return payment.reload()

	def test_one_payment_becomes_one_donation_per_trust(self):
		payment = self.pay(self.donate())
		self.assertEqual((payment.status, payment.receipt_status, payment.total), ("Paid", "Issued", 9000))
		donations = frappe.get_all("Donation", {"payment": payment.name}, ["trust", "amount", "receipt_no"])
		self.assertEqual(
			{d.trust: d.amount for d in donations}, {"Sample Education Trust": 6500, "Sample Health Trust": 2500}
		)
		self.assertTrue(all(d.receipt_no for d in donations))
		self.assertTrue(payments.get_receipt_pdf(payment).startswith(b"%PDF"))

	def test_paying_twice_records_once(self):
		payment = self.donate()
		self.pay(payment)
		self.pay(payment)
		payments.mark_failed(payment.name)
		self.assertEqual(frappe.db.count("Donation", {"payment": payment.name}), 2)
		self.assertEqual(payment.reload().status, "Paid")

	def test_failed_payment_can_be_retried(self):
		payment = self.pay(self.donate(), 0)
		self.assertEqual(payment.status, "Failed")
		self.assertFalse(frappe.db.exists("Donation", {"payment": payment.name}))
		self.assertEqual(self.pay(payment).status, "Paid")

	def test_limit_is_per_trust(self):
		payment = self.pay(self.donate({"Scholarships": 100000, "Eye Camps": 100000}))
		self.assertEqual(payment.receipt_status, "Issued")

	def test_missing_scan_withholds_receipt_until_staff_accept(self):
		payment = self.pay(self.donate({"Scholarships": 60000, "School Meals": 40001}))
		self.assertEqual((payment.status, payment.receipt_status), ("Paid", "Withheld"))
		self.assertRaises(frappe.ValidationError, payments.get_receipt_pdf, payment)

		with patch("donation_portal.api.read_scan", return_value=("png", PNG)):
			api.upload_scan(payment.access_key)
		self.assertEqual(payment.reload().receipt_status, "Withheld")

		frappe.set_user("Administrator")
		donor = frappe.get_doc("Donor", payment.donor)
		self.assertTrue(donor.pan_scan.startswith("/private/"))
		donor.pan_scan_status = "Accepted"
		donor.save()
		self.assertEqual(payment.reload().receipt_status, "Issued")

	def test_scan_given_at_checkout(self):
		payment = self.pay(self.donate({"Scholarships": 150000}, scan=("png", PNG)))
		self.assertEqual(payment.receipt_status, "Issued")

	def test_guest_cannot_change_existing_donor(self):
		first = self.donate()
		second = self.donate(donor_name="Somebody Else")
		self.assertEqual(first.donor, second.donor)
		self.assertEqual(frappe.db.get_value("Donor", first.donor, "donor_name"), "Test Donor")
		self.assertEqual(second.donor_name, "Somebody Else")

	def test_refuses_bad_input(self):
		for changes in (
			{"passport_type": "Foreign"},
			{"consent": 0},
			{"pan": "12345"},
			{"pincode": "0123"},
			{"email": "nope"},
			{"items": []},
			{"items": [{"purpose": "nothing", "amount": 500}]},
			{"items": [{"purpose": self.purposes["Eye Camps"], "amount": "nan"}]},
			{"items": [{"purpose": self.purposes["Eye Camps"], "amount": "inf"}]},
			{"items": [{"purpose": self.purposes["Eye Camps"], "amount": -500}]},
			{"items": [{"purpose": self.purposes["Eye Camps"], "amount": 99}]},
		):
			with self.subTest(changes=changes):
				self.assertRaises(frappe.ValidationError, self.donate, **changes)

	def test_foreign_interest_takes_no_payment(self):
		frappe.set_user("Guest")
		before = frappe.db.count("Donation Payment")
		data = {
			"donor_name": "Overseas Donor",
			"email": "o@example.com",
			"mobile": "+447700900123",
			"country": "United Kingdom",
			"items": [{"purpose": self.purposes["Eye Camps"], "amount": 2500}],
		}
		reference = api.submit_interest(json.dumps(data))["reference"]
		self.assertEqual(frappe.db.get_value("Donation Interest", reference, "total"), 2500)
		self.assertEqual(frappe.db.count("Donation Payment"), before)

	def make_razorpay_payment(self):
		self.settings.payment_mode = "Razorpay Test"
		self.settings.save()
		payment = self.donate()
		with patch("donation_portal.razorpay.call", return_value={"id": "order_1"}):
			options = api.start_payment(payment.access_key)["options"]
		self.assertEqual((options["amount"], options["order_id"]), (900000, "order_1"))
		return payment.reload()

	def test_razorpay_needs_signature_and_full_capture(self):
		payment = self.make_razorpay_payment()
		self.assertRaises(frappe.ValidationError, api.finish_demo, payment.access_key, 1)
		self.assertRaises(frappe.ValidationError, api.finish_razorpay, payment.access_key, "pay_1", "bad")

		signature = hmac.new(b"secret", b"order_1|pay_1", hashlib.sha256).hexdigest()
		entity = {"order_id": "order_1", "amount": 100, "status": "captured"}
		with patch("donation_portal.razorpay.call", return_value=entity):
			api.finish_razorpay(payment.access_key, "pay_1", signature)
			self.assertEqual(payment.reload().status, "Pending")
			entity["amount"] = 900000
			api.finish_razorpay(payment.access_key, "pay_1", signature)
		self.assertEqual(payment.reload().status, "Paid")

	def test_live_keys_are_refused(self):
		self.settings.razorpay_key_id = "rzp_live_abc"
		self.assertRaises(frappe.ValidationError, self.settings.save)

	def test_offline_entry_and_locked_status(self):
		donor = frappe.get_doc("Donor", self.donate().donor)
		frappe.set_user("Administrator")
		payment = frappe.get_doc(
			{
				"doctype": "Donation Payment",
				"donor": donor.name,
				"mode": "Bank Transfer",
				"status": "Paid",
				"items": [{"purpose": self.purposes["Eye Camps"], "amount": 2500}],
			}
		).insert()
		self.assertEqual((payment.status, payment.source), ("Pending", "Offline"))
		self.assertRaises(frappe.ValidationError, payment.record_offline_payment)
		payment.reference_no = "UTR123"
		payment.save()
		payment.record_offline_payment()
		payment.reload()
		self.assertEqual((payment.status, payment.receipt_status), ("Paid", "Issued"))
		payment.remarks = "Walk-in"
		payment.save()
		payment.items[0].amount = 9
		self.assertRaises(frappe.ValidationError, payment.save)
		payment.reload().status = "Failed"
		self.assertRaises(frappe.ValidationError, payment.save)
		self.assertRaises(frappe.ValidationError, payment.reload().delete)

	def test_viewer_cannot_see_pan(self):
		payment = self.pay(self.donate())
		frappe.set_user("Administrator")
		user = frappe.get_doc(
			{"doctype": "User", "email": "viewer@example.com", "first_name": "Viewer", "send_welcome_email": 0}
		).insert()
		user.add_roles("Donation Viewer")
		frappe.set_user(user.name)
		self.assertFalse(frappe.has_permission("Donor", "read"))
		doc = frappe.get_doc("Donation Payment", payment.name)
		doc.check_permission("read")
		doc.apply_fieldlevel_read_permissions()
		self.assertFalse(doc.get("pan"))
		self.assertRaises(frappe.PermissionError, staff_receipt, payment.name)
		rows = register({"from_date": payment.payment_date, "to_date": payment.payment_date})[1]
		self.assertIn(payment.name, [d.payment for d in rows])

	def test_helpers(self):
		self.assertEqual([inr(100), inr(125000), inr(12345678.5)], ["₹100", "₹1,25,000", "₹1,23,45,678.50"])
		self.assertEqual(clean_pan(" abcpd1234e "), "ABCPD1234E")
		row = {"purpose": self.purposes["Eye Camps"], "amount": 100}
		self.assertEqual(get_basket([row, row])[0]["amount"], 200)


PNG = bytes.fromhex(
	"89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
	"0000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)
