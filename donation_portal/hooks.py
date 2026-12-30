app_name = "donation_portal"
app_title = "Donation Portal"
app_publisher = "Donation Portal Developer"
app_description = "Donation portal for non-profit organisations"
app_email = "dev@example.com"
app_license = "mit"

add_to_apps_screen = [
	{
		"name": "donation_portal",
		"logo": "/assets/donation_portal/images/logo.svg",
		"title": "Donation Portal",
		"route": "/desk/donation-portal",
		"has_permission": "donation_portal.permissions.has_app_permission",
	}
]

after_install = "donation_portal.install.after_install"
