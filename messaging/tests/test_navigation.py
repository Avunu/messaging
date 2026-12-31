# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""The app's place in the desk: the apps screen, its icon and its sidebar."""

import json
from pathlib import Path

import frappe
from frappe.tests.classes import IntegrationTestCase

import messaging
from messaging.apps_screen import has_permission

PACKAGE = Path(messaging.__file__).parent
SIDEBAR = json.loads((PACKAGE / "messaging/sidebar/messaging/messaging.json").read_text())


class TestNavigation(IntegrationTestCase):
	def tearDown(self) -> None:
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def user(self, *roles: str) -> str:
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": f"{frappe.generate_hash(length=8)}@example.com",
				"first_name": "Nav",
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert(ignore_permissions=True)
		return str(user.name)

	def test_the_app_shows_to_who_can_use_it(self) -> None:
		self.assertTrue(has_permission())
		for role, shown in (("Inbox User", True), ("Newsletter Manager", True), ("Report Manager", False)):
			with self.subTest(role=role):
				frappe.set_user("Administrator")
				frappe.set_user(self.user(role))
				self.assertEqual(has_permission(), shown)

	def test_the_apps_screen_opens_the_workspace(self) -> None:
		(entry,) = frappe.get_hooks("add_to_apps_screen", app_name="messaging")
		self.assertEqual(entry["route"], "/desk/messaging")
		self.assertTrue(frappe.db.exists("Workspace", "Messaging"))

	def test_every_sidebar_link_leads_somewhere_and_has_an_icon(self) -> None:
		for item in SIDEBAR["items"]:
			with self.subTest(item=item["label"]):
				self.assertTrue(item["icon"])
				if item["type"] == "Link":
					self.assertTrue(frappe.db.exists(item["link_type"], item["link_to"]))
