# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""Server side of the standalone chat app at /messaging (www/messaging), which a phone can install.

It shows the same chat the desk does (public/js/chat) inside a page of its own (public/js/portal).
Signing in is Frappe core's job: a Guest is sent to /login, which comes back here.
"""

from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.sessions import get_csrf_token
from frappe.translate import get_messages_for_boot
from frappe.utils.jinja_globals import bundled_asset
from frappe.website.page_renderers.base_renderer import BaseRenderer
from werkzeug.wrappers import Response

from messaging.messaging.api.chat.helpers import has_unrestricted_permission

PAGE = "/messaging"
WORKER = "messaging/sw.js"
SCRIPT = "messaging-portal.bundle.js"
STYLE = "messaging-portal.bundle.css"


def deny_framing() -> None:
	"""Refuse to be shown in a frame on another site. frappe.app adds these to the response."""
	frappe.local.response_headers.set("X-Frame-Options", "DENY")
	frappe.local.response_headers.set("Content-Security-Policy", "frame-ancestors 'none'")


def require_login() -> None:
	"""Send a Guest to /login, coming back to the app once signed in."""
	if frappe.session.user == "Guest":
		frappe.flags.redirect_location = f"/login?{urlencode({'redirect-to': PAGE})}"
		# Not frappe.redirect, whose 301 a browser would remember once the user has signed in.
		raise frappe.Redirect(302)


def has_access() -> bool:
	"""Whether the user may read the site's conversations, as every endpoint of the chat asks."""
	return has_unrestricted_permission("read")


def set_forbidden_context(context: frappe._dict) -> None:
	"""The page for a user without access, with a way to sign in as someone else."""
	context.http_status_code = 403
	context.forbidden = True
	context.title = _("Not permitted")
	context.message = _("Messaging is only for users who may read the site's conversations.")
	context.signed_in_as = frappe.db.get_value("User", frappe.session.user, "email")


def set_portal_context(context: frappe._dict) -> None:
	"""What index.html hands to the app. It is kept on the device for offline use, so no messages."""
	full_name, theme = frappe.db.get_value("User", frappe.session.user, ["full_name", "desk_theme"])
	may_create_contact = frappe.has_permission("Contact", "create")
	context.title = _("Messaging")
	context.forbidden = False
	context.boot = {
		"user": frappe.session.user,
		"full_name": full_name,
		"theme": theme or "Light",
		"csrf_token": get_csrf_token(),
		"sitename": frappe.local.site,
		"socketio_port": frappe.conf.get("socketio_port") or 9000,
		"dev_server": bool(frappe._dev_server),
		"lang": frappe.local.lang,
		"messages": get_messages_for_boot(),
		"permissions": {
			"create": has_unrestricted_permission("create"),
			"write": has_unrestricted_permission("write"),
			"delete": has_unrestricted_permission("delete"),
			"createContact": bool(may_create_contact),
		},
		# What the service worker keeps so that the page opens offline.
		"assets": [bundled_asset(SCRIPT), bundled_asset(STYLE)],
	}


@frappe.whitelist()
def get_session() -> dict[str, str]:
	"""Who is signed in and their CSRF token. A Guest is refused, which tells the app to sign in.

	A page opened from the device's copy, and the service worker, have no current token otherwise.
	"""
	return {"user": str(frappe.session.user), "csrf_token": get_csrf_token()}


class ServiceWorkerPage(BaseRenderer):
	"""/messaging/sw.js, the worker for offline use and notifications.

	A worker may only control pages below its own address unless the server allows more, which the
	files under /assets cannot say. The code itself is a bundle; its address changes with each
	build, so a browser sees a new worker then.
	"""

	def can_render(self) -> bool:
		return self.path == WORKER

	def render(self) -> Response:
		script = frappe.as_json(bundled_asset("messaging-worker.bundle.js"))
		response = Response(f"importScripts({script});\n", mimetype="text/javascript")
		response.headers["Service-Worker-Allowed"] = PAGE
		response.headers["Cache-Control"] = "no-cache"
		return response
