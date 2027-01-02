# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""/messaging: the page of the standalone chat app (see messaging/portal.py)."""

import frappe

from messaging.portal import (
	deny_framing,
	has_access,
	require_login,
	set_forbidden_context,
	set_portal_context,
)

# Each response carries the visitor's own CSRF token and permissions.
no_cache = True


def get_context(context: frappe._dict) -> None:
	deny_framing()
	require_login()
	if has_access():
		set_portal_context(context)
	else:
		set_forbidden_context(context)
