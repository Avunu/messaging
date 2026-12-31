# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""Who sees this app on the apps screen."""

import frappe

BROADCAST_DOCTYPES = ("Group Text Message", "Messaging Group", "Newsletter")


def has_permission() -> bool:
	"""Answer add_to_apps_screen: whether this user has an inbox or broadcasts to open.

	The inbox goes by role: every user may read the Communications they made themselves, so a
	permission check on that DocType would show the app to everyone.
	"""
	if "Inbox User" in frappe.get_roles():
		return True
	return any(frappe.has_permission(doctype, "read") for doctype in BROADCAST_DOCTYPES)
