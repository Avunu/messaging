# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

app_description = "Chat inbox for email and SMS, Twilio group texts and newsletter merge tags"
app_email = "mail@avunu.net"
app_license = "MIT"
app_name = "messaging"
app_publisher = "Avunu LLC"
app_title = "Messaging"

# The app's place on the apps screen, and the logo frappe's About dialog shows. app_logo_url would
# change the site's own logo.
add_to_apps_screen = [
	{
		"name": "messaging",
		"logo": "/assets/messaging/images/messaging-logo.svg",
		"title": "Messaging",
		"route": "/desk/messaging",
		"has_permission": "messaging.apps_screen.has_permission",
	}
]

# App includes - Vite-built assets (like frappe_editor pattern)
# Direct /assets/ path bypasses assets.json lookup, cache-busting via build_version query param
app_include_js = [
	"chat.bundle.js",  # Will resolve to /assets/messaging/dist/js/chat.bundle.[hash].js
]
app_include_css = [
	"chat.bundle.css",  # Will resolve to /assets/messaging/dist/css/chat.bundle.[hash].css
]

doc_events = {
	"Communication": {
		"after_insert": "messaging.messaging.api.chat.api.notify_new_communication",
	},
}
doctype_js = {
	"Contact": "public/js/contact.js",
	"Communication": "public/js/communication.js",
	"Email Group": "public/js/group_members.js",
	"Messaging Group": "public/js/group_members.js",
}
doctype_list_js = {
	"Contact": "public/js/contact_list.js",
}
export_python_type_annotations = True
extend_doctype_class = {
	"Contact": "messaging.messaging.custom.contact.Contact",
	"Contact Phone": "messaging.messaging.custom.contact_phone.ContactPhone",
	"Newsletter": "messaging.messaging.custom.newsletter.Newsletter",
}
# The tags the ui_text_editor app's merge tag picker offers in a Newsletter. Unread without that app.
merge_tag_sources = {
	"Newsletter": {
		"message": {"method": "messaging.messaging.custom.newsletter.merge_tags"},
	},
}
# /messaging/sw.js, the service worker of the chat.
page_renderer = ["messaging.portal.ServiceWorkerPage"]
required_apps = ["newsletter"]
send_sms = ["messaging.messaging.api.twilio_sms.send_sms"]
scheduler_events = {
	"all": [
		"messaging.messaging.doctype.group_text_message.send_scheduled_messages",
	],
}

# Install/migrate hooks for doctype view registration
after_install = "messaging.config.after_install"
after_migrate = "messaging.config.after_migrate"
after_uninstall = "messaging.config.after_uninstall"
