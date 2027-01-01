# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""The standalone chat app: its page, its session endpoint and its service worker."""

import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests.classes import IntegrationTestCase
from frappe.utils import set_request
from frappe.website.serve import get_response

import messaging
from messaging import portal
from messaging.tests.utils import as_user, make_user

PUBLIC = Path(messaging.__file__).parent / "public"
ASSETS = {name: f"/assets/messaging/dist/{name}" for name in (portal.SCRIPT, portal.STYLE)}


def bundled(name: str, *_args: object) -> str:
	"""The tests run without a build, so without the addresses it gives the bundles."""
	return ASSETS.get(name, f"/assets/messaging/dist/{name}")


@patch("frappe.utils.jinja_globals.bundled_asset", bundled)
@patch("messaging.portal.bundled_asset", bundled)
class TestPortal(IntegrationTestCase):
	def tearDown(self) -> None:
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def get(self, path: str):
		set_request(method="GET", path=path)
		return get_response()

	def test_a_guest_is_sent_to_sign_in_and_back(self) -> None:
		with as_user("Guest"):
			response = self.get("messaging")
		self.assertEqual(response.status_code, 302)
		self.assertEqual(response.headers["Location"], "/login?redirect-to=%2Fmessaging")

	def test_a_user_without_the_inbox_is_refused(self) -> None:
		with as_user(make_user()):
			response = self.get("messaging")
		self.assertEqual(response.status_code, 403)
		self.assertNotIn("messaging_boot", response.get_data(as_text=True))

	def test_the_page_hands_over_the_user_and_what_they_may_do(self) -> None:
		user = make_user(roles=("Inbox User",))
		with as_user(user):
			page = self.get("messaging").get_data(as_text=True)
			context = frappe._dict()
			portal.set_portal_context(context)
		boot = context.boot
		assert boot
		self.assertIn("window.messaging_boot", page)
		self.assertIn(ASSETS[portal.SCRIPT], page)
		self.assertEqual(boot["user"], user)
		self.assertEqual(boot["assets"], list(ASSETS.values()))
		self.assertEqual(
			{name: boot["permissions"][name] for name in ("create", "write", "delete")},
			{"create": True, "write": False, "delete": True},
		)

	def test_the_session_endpoint_names_the_user(self) -> None:
		user = make_user(roles=("Inbox User",))
		with as_user(user):
			session = portal.get_session()
		self.assertEqual(session["user"], user)
		self.assertTrue(session["csrf_token"])
		self.assertNotIn(portal.get_session, frappe.guest_methods)

	def test_the_worker_may_control_the_page(self) -> None:
		with as_user("Guest"):
			response = self.get("messaging/sw.js")
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "text/javascript")
		self.assertEqual(response.headers["Service-Worker-Allowed"], "/messaging")
		self.assertIn("messaging-worker.bundle.js", response.get_data(as_text=True))

	def test_the_manifest_names_files_that_exist(self) -> None:
		manifest = json.loads((PUBLIC / "messaging.webmanifest").read_text())
		self.assertEqual(manifest["start_url"], portal.PAGE)
		for icon in manifest["icons"]:
			with self.subTest(icon["src"]):
				self.assertTrue((PUBLIC / icon["src"].removeprefix("/assets/messaging/")).is_file())
