# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""The group members editor's endpoints, on an Email Group and on a Messaging Group."""

from typing import Any
from unittest.mock import patch

import frappe
from frappe.tests.classes import IntegrationTestCase

from messaging.messaging.api import group_members as api
from messaging.tests.utils import as_user, make_contact, make_user, unique_phone


class GroupTestCase(IntegrationTestCase):
	def setUp(self) -> None:
		frappe.set_user("Administrator")
		self.tag = frappe.generate_hash(length=8)
		self.email_group = self.make("Email Group")
		self.messaging_group = self.make("Messaging Group")

	def tearDown(self) -> None:
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def make(self, doctype: str, **fields: Any) -> str:
		doc = frappe.get_doc(
			{"doctype": doctype, "title": f"{doctype} {frappe.generate_hash(length=8)}", **fields}
		)
		return str(doc.insert().name)

	def address(self, who: str) -> str:
		return f"{who}-{self.tag}@example.com"

	def contact(self, who: str, **fields: Any) -> str:
		return str(make_contact(email=self.address(who), first_name=who, last_name=self.tag, **fields).name)


class TestEmailGroup(GroupTestCase):
	def ids(self, **kwargs: Any) -> list[str]:
		members = api.get_members("Email Group", self.email_group, **kwargs)["members"]
		return [str(m["email"]).split("-")[0] for m in members]

	def test_pasted_addresses_are_added_once(self) -> None:
		text = f"Ann <{self.address('ann')}>; {self.address('bob')},{self.address('BOB')}\nnot an address"
		result = api.add_members("Email Group", self.email_group, emails=text)
		self.assertEqual((result["changed"], result["total"]), (2, 2))
		self.assertEqual(result["unknown"], ["not an address"])

		again = api.add_members("Email Group", self.email_group, emails=self.address("ann"))
		self.assertEqual((again["changed"], again["skipped"]), (0, 1))
		self.assertEqual(frappe.db.get_value("Email Group", self.email_group, "total_subscribers"), 2)

	def test_a_member_is_shown_as_its_contact(self) -> None:
		contact = self.contact("ann", phone=unique_phone())
		api.add_members("Email Group", self.email_group, contacts=[contact])
		member = api.get_members("Email Group", self.email_group)["members"][0]
		self.assertEqual((member["contact"], member["title"]), (contact, f"ann {self.tag}"))

	def test_an_unsubscribed_contact_stays_unsubscribed(self) -> None:
		contacts = [self.contact(who, unsubscribed=1) for who in ("ann", "bob")]
		api.add_members("Email Group", self.email_group, contacts=contacts[:1], emails=self.address("bob"))
		result = api.get_members("Email Group", self.email_group, status="Unsubscribed")
		self.assertEqual((result["matching"], result["unsubscribed"]), (2, 2))

	def test_search_status_and_pages(self) -> None:
		self.contact("ann")
		text = "\n".join(self.address(who) for who in ("ann", "bob", "cat"))
		api.add_members("Email Group", self.email_group, emails=text)
		bob = api.get_members("Email Group", self.email_group, search="bob")["members"][0]
		self.assertEqual(api.set_unsubscribed(self.email_group, [bob["id"]], True)["changed"], 1)

		self.assertEqual(self.ids(), ["ann", "bob", "cat"])
		self.assertEqual(self.ids(start=1, page_length=1), ["bob"])
		self.assertEqual(self.ids(status="Subscribed"), ["ann", "cat"])
		self.assertEqual(self.ids(search=f"ann {self.tag}"), ["ann"])
		counts = api.get_members("Email Group", self.email_group, search="cat")
		self.assertEqual((counts["matching"], counts["total"], counts["unsubscribed"]), (1, 3, 1))

		api.set_unsubscribed(self.email_group, [bob["id"]], False)
		self.assertEqual(self.ids(status="Unsubscribed"), [])

	def test_only_this_groups_members_are_changed(self) -> None:
		other = self.make("Email Group")
		api.add_members("Email Group", other, emails=self.address("ann"))
		member = api.get_members("Email Group", other)["members"][0]["id"]
		self.assertEqual(api.remove_members("Email Group", self.email_group, [member])["changed"], 0)
		self.assertEqual(api.set_unsubscribed(self.email_group, [member], True)["changed"], 0)

		removed = api.remove_members("Email Group", other, frappe.as_json([member]))
		self.assertEqual((removed["changed"], removed["total"]), (1, 0))

	def test_the_welcome_email_goes_to_subscribers_only(self) -> None:
		template = frappe.get_doc(
			{"doctype": "Email Template", "name": self.tag, "subject": "Welcome", "response": "Hello"}
		).insert()
		group = self.make("Email Group", welcome_email_template=template.name)
		self.contact("ann", unsubscribed=1)
		with patch("frappe.sendmail") as sendmail:
			api.add_members("Email Group", group, emails=f"{self.address('ann')},{self.address('bob')}")
		self.assertEqual([call.args[0] for call in sendmail.call_args_list], [self.address("bob")])

	def test_search_contacts_leaves_out_members_and_contacts_without_an_address(self) -> None:
		ann = self.contact("ann")
		bob = self.contact("bob")
		make_contact(phone=unique_phone(), first_name="cat", last_name=self.tag)
		api.add_members("Email Group", self.email_group, contacts=[ann])
		found = api.search_contacts("Email Group", self.email_group, self.tag)
		self.assertEqual([c["id"] for c in found], [bob])
		self.assertEqual(api.search_contacts("Email Group", self.email_group, " "), [])


class TestMessagingGroup(GroupTestCase):
	def test_contacts_are_added_and_linked(self) -> None:
		ann, bob = self.contact("ann"), self.contact("bob")
		result = api.add_members(
			"Messaging Group",
			self.messaging_group,
			contacts=frappe.as_json([ann]),
			emails=f"{self.address('ann')}, {self.address('bob')}, {self.address('nobody')}",
		)
		self.assertEqual((result["changed"], result["total"]), (2, 2))
		self.assertEqual(result["unknown"], [self.address("nobody")])
		for contact in (ann, bob):
			link = {"link_doctype": "Messaging Group", "link_name": self.messaging_group, "parent": contact}
			self.assertTrue(frappe.db.exists("Dynamic Link", link))

		found = api.search_contacts("Messaging Group", self.messaging_group, self.tag)
		self.assertEqual(found, [])

	def test_members_are_listed_and_removed(self) -> None:
		contacts = [self.contact("ann"), self.contact("bob", unsubscribed=1)]
		api.add_members("Messaging Group", self.messaging_group, contacts=contacts)

		page = api.get_members("Messaging Group", self.messaging_group)
		self.assertEqual([m["id"] for m in page["members"]], contacts)
		self.assertEqual((page["total"], page["unsubscribed"]), (2, 1))
		found = api.get_members("Messaging Group", self.messaging_group, search="bob", status="Unsubscribed")
		self.assertEqual([m["email"] for m in found["members"]], [self.address("bob")])
		self.assertEqual(found["matching"], 1)

		self.assertEqual(
			api.remove_members("Messaging Group", self.messaging_group, contacts[:1])["total"], 1
		)
		link = {"link_doctype": "Messaging Group", "link_name": self.messaging_group, "parent": contacts[0]}
		self.assertFalse(frappe.db.exists("Dynamic Link", link))
		self.assertTrue(frappe.db.exists("Contact", contacts[0]))
		self.assertEqual(api.remove_members("Messaging Group", self.messaging_group, ["x"])["changed"], 0)

	def test_each_of_two_linked_groups_names_the_other(self) -> None:
		group = self.make("Messaging Group", email_group=self.email_group)
		self.assertEqual(api.get_members("Email Group", self.email_group)["linked_group"], group)
		self.assertEqual(api.get_members("Messaging Group", group)["linked_group"], self.email_group)

		# Only to a user who may read the other one.
		allowed = frappe.has_permission
		for doctype, name, other in (
			("Email Group", self.email_group, "Messaging Group"),
			("Messaging Group", group, "Email Group"),
		):
			with (
				self.subTest(doctype),
				patch.object(
					frappe,
					"has_permission",
					side_effect=lambda dt, *a, other=other, **kw: dt != other and allowed(dt, *a, **kw),
				),
			):
				self.assertIsNone(api.get_members(doctype, name)["linked_group"])


class TestPermissions(GroupTestCase):
	def test_only_groups_have_members(self) -> None:
		with self.assertRaises(frappe.ValidationError):
			api.get_members("User", "Administrator")

	def test_a_user_without_the_role_reads_and_changes_nothing(self) -> None:
		with as_user(make_user()):
			for doctype, name in (
				("Email Group", self.email_group),
				("Messaging Group", self.messaging_group),
			):
				for fn, args in (
					(api.get_members, ()),
					(api.search_contacts, ("x",)),
					(api.add_members, ()),
					(api.remove_members, (["x"],)),
				):
					with self.subTest(f"{fn.__name__} {doctype}"), self.assertRaises(frappe.PermissionError):
						fn(doctype, name, *args)
			with self.assertRaises(frappe.PermissionError):
				api.set_unsubscribed(self.email_group, ["x"], True)

	def test_a_contacts_details_are_left_out_for_a_user_who_may_not_read_it(self) -> None:
		contact = self.contact("ann")
		api.add_members("Messaging Group", self.messaging_group, contacts=[contact])
		with patch.object(api, "_readable_contacts", return_value=[]):
			member = api.get_members("Messaging Group", self.messaging_group)["members"][0]
		self.assertEqual((member["title"], member["email"]), (f"ann {self.tag}", None))

	def test_changes_are_post_only(self) -> None:
		for fn in (api.add_members, api.remove_members, api.set_unsubscribed):
			with self.subTest(fn.__name__):
				self.assertEqual(list(frappe.allowed_http_methods_for_whitelisted_func[fn]), ["POST"])
