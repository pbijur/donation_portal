"""Small Razorpay client. Only test keys are accepted in this prototype."""

import hashlib
import hmac

import frappe
import requests
from frappe import _

from donation_portal.utils import get_settings

API = "https://api.razorpay.com/v1"


def get_keys():
	settings = get_settings()
	key_id = (settings.razorpay_key_id or "").strip()
	secret = settings.get_password("razorpay_key_secret", raise_exception=False)
	if not key_id.startswith("rzp_test_") or not secret:
		frappe.throw(_("Online payment is not set up yet. Please contact us."))
	return key_id, secret


def call(method, path, payload=None):
	try:
		response = requests.request(method, f"{API}/{path}", json=payload, auth=get_keys(), timeout=20)
		response.raise_for_status()
		return response.json()
	except requests.RequestException:
		frappe.log_error(title="Donation Portal: Razorpay request failed")
		frappe.throw(_("The payment service could not be reached. Please try again in a few minutes."))


def create_order(payment):
	return call(
		"POST",
		"orders",
		{
			"amount": round(payment.total * 100),
			"currency": "INR",
			"receipt": payment.name,
			"notes": {"donation_payment": payment.name},
		},
	)


def confirm_captured(payment, payment_id):
	"""Ask Razorpay itself whether the full amount was received for this order."""
	amount = round(payment.total * 100)
	entity = call("GET", f"payments/{payment_id}")
	if entity.get("order_id") != payment.order_id or entity.get("amount") != amount:
		return False
	if entity.get("status") == "authorized":
		entity = call("POST", f"payments/{payment_id}/capture", {"amount": amount, "currency": "INR"})
	return entity.get("status") == "captured"


def signature_ok(message, signature, secret):
	if isinstance(message, str):
		message = message.encode()
	expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
	return hmac.compare_digest(expected.encode(), str(signature or "").encode())
