# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""The Contact Spreadsheet report: which contacts it lists, and what an edited cell changes."""

from typing import Any
from unittest.mock import patch

import frappe
from frappe.desk.query_report import run
from frappe.tests.classes import IntegrationTestCase

from messaging.messaging.report.contact_spreadsheet import contact_spreadsheet as report
from messaging.tests.utils import as_user, make_contact, make_user, unique_phone

REPORT = "Contact Spreadsheet"


class TestContactSpreadsheet(IntegrationTestCase):
	def setUp(self) -> None:
		frappe.set_user("Administrator")
		frappe.db.set_single_value("System Settings", "country", "United States")
		self.company = f"Acme {frappe.generate_hash(length=8)}"
		self.phone = unique_phone()
		self.email = f"{frappe.generate_hash(length=8)}@example.com"
		self.contact = make_contact(phone=self.phone, email=self.email, company_name=self.company)

	def tearDown(self) -> None:
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def listed(self, **filters: Any) -> list[str]:
		_columns, rows = report.execute({"company_name": self.company, **filters})
		return [row["name"] for row in rows]

	def update(self, fieldname: str, value: Any) -> dict[str, Any]:
		return report.update_contact(str(self.contact.name), fieldname, value)

	def rows_of(self, table: str, key: str) -> list[str]:
		self.contact.reload()
		return [row.get(key) for row in self.contact.get(table)]

	def test_the_report_runs_and_lists_a_row_per_contact(self) -> None:
		group = frappe.get_doc(
			{
				"doctype": "Messaging Group",
				"title": f"Group {self.company}",
				"members": [{"contact": self.contact.name}],
			}
		).insert()
		result = run(REPORT, filters={"company_name": self.company})
		(row,) = result["result"]
		self.assertEqual((row["email_id"], row["mobile_no"]), (self.email, self.phone))
		self.assertEqual(row["messaging_groups"], group.name)
		self.assertIn("messaging_groups", [column["fieldname"] for column in result["columns"]])

	def test_a_group_the_user_may_not_read_is_left_out(self) -> None:
		for title in ("Shown", "Hidden"):
			frappe.get_doc(
				{
					"doctype": "Messaging Group",
					"title": f"{title} {self.company}",
					"members": [{"contact": self.contact.name}],
				}
			).insert()
		get_list = frappe.get_list

		def readable(doctype: str, **kwargs: Any) -> list[Any]:
			found = get_list(doctype, **kwargs)
			return [n for n in found if "Hidden" not in n] if doctype == "Messaging Group" else found

		with patch.object(frappe, "get_list", side_effect=readable):
			_columns, (row,) = report.execute({"company_name": self.company})
		self.assertEqual(row["messaging_groups"], f"Shown {self.company}")

	def test_a_saved_cell_of_a_contact_the_user_may_not_read_is_no_error(self) -> None:
		with patch.object(report, "_rows", return_value=[]):
			self.assertEqual(self.update("designation", "Clerk"), {"name": self.contact.name})
		self.assertEqual(frappe.db.get_value("Contact", self.contact.name, "designation"), "Clerk")

	def test_the_filters_narrow_the_list(self) -> None:
		bare = make_contact(company_name=self.company, consent_sms=1, unsubscribed=1)
		group = frappe.get_doc(
			{"doctype": "Messaging Group", "title": self.company, "members": [{"contact": bare.name}]}
		).insert()
		empty = frappe.get_doc({"doctype": "Messaging Group", "title": f"{self.company} 2"}).insert()
		reached, unreached = [self.contact.name], [bare.name]
		for filters, expected in (
			({}, reached + unreached),
			({"search": self.email}, reached),
			({"search": self.phone[-6:]}, reached),
			({"missing": "Email"}, unreached),
			({"missing": "Mobile"}, unreached),
			({"missing": "SMS Consent"}, reached),
			({"subscription": "Subscribed"}, reached),
			({"subscription": "Unsubscribed"}, unreached),
			({"messaging_group": group.name}, unreached),
			({"messaging_group": empty.name}, []),
		):
			with self.subTest(filters=filters):
				self.assertCountEqual(self.listed(**filters), expected)

	def test_an_edited_cell_is_stored_and_its_row_returned(self) -> None:
		row = self.update("first_name", "  Zoe ")
		self.assertEqual(row["first_name"], "Zoe")
		self.assertEqual(frappe.db.get_value("Contact", self.contact.name, "full_name"), "Zoe Contact")
		self.assertEqual(self.update("consent_sms", "1")["consent_sms"], 1)
		self.assertEqual(self.update("consent_sms", 0)["consent_sms"], 0)

	def test_a_new_address_replaces_the_primary_one(self) -> None:
		self.assertEqual(self.update("email_id", "New@Example.com")["email_id"], "new@example.com")
		self.assertEqual(self.rows_of("email_ids", "email_id"), ["new@example.com"])
		self.assertFalse(self.update("email_id", "")["email_id"])
		self.assertEqual(self.rows_of("email_ids", "email_id"), [])
		with self.assertRaises(frappe.ValidationError):
			self.update("email_id", "not an address")

	def test_an_address_the_contact_has_becomes_the_primary_one(self) -> None:
		self.contact.append("email_ids", {"email_id": "second@example.com"})
		self.contact.save()
		self.assertEqual(self.update("email_id", "second@example.com")["email_id"], "second@example.com")
		self.assertCountEqual(self.rows_of("email_ids", "email_id"), [self.email, "second@example.com"])
		# The same again changes nothing.
		self.assertEqual(self.update("email_id", "second@example.com")["email_id"], "second@example.com")

	def test_a_number_is_stored_as_e164(self) -> None:
		number = unique_phone()
		typed = f"({number[2:5]}) {number[5:8]}-{number[8:]}"
		self.assertEqual(self.update("mobile_no", typed)["mobile_no"], number)
		self.assertEqual(self.rows_of("phone_nos", "phone"), [number])

	def test_a_number_in_two_columns_changes_in_one(self) -> None:
		self.contact.phone_nos[0].is_primary_phone = 1
		self.contact.save()
		number = unique_phone()
		row = self.update("mobile_no", number)
		self.assertEqual((row["mobile_no"], row["phone"]), (number, self.phone))
		row = self.update("mobile_no", self.phone)
		self.assertEqual((row["mobile_no"], row["phone"]), (self.phone, self.phone))
		row = self.update("mobile_no", "")
		self.assertEqual((row["mobile_no"] or "", row["phone"]), ("", self.phone))

	def test_only_the_columns_can_be_edited(self) -> None:
		for field in ("user", "owner", "full_name", "messaging_groups"):
			with self.subTest(field=field), self.assertRaises(frappe.ValidationError):
				self.update(field, "x")
		for field in ("email_id", "first_name", "user"):
			with self.subTest(field=field), self.assertRaises(frappe.ValidationError):
				report.update_contacts([str(self.contact.name)], field, "x")

	def test_many_contacts_are_set_at_once(self) -> None:
		other = make_contact(company_name=self.company)
		names = [str(self.contact.name), str(other.name)]
		result = report.update_contacts(frappe.as_json([*names, "No Such Contact"]), "consent_sms", 1)
		self.assertCountEqual([row["name"] for row in result["rows"]], names)
		self.assertTrue(all(row["consent_sms"] for row in result["rows"]))
		self.assertEqual(list(result["errors"]), ["No Such Contact"])
		self.assertEqual(report.update_contacts([], "consent_sms", 1), {"rows": [], "errors": {}})
		with self.assertRaises(frappe.ValidationError):
			report.update_contacts([str(i) for i in range(report.MAX_BULK + 1)], "consent_sms", 1)

	def test_a_user_sees_and_edits_only_what_they_may(self) -> None:
		group = frappe.get_doc({"doctype": "Messaging Group", "title": self.company}).insert()
		# Everyone may read and change the contacts they own, and no others.
		with as_user(make_user(roles=("Inbox User",))):
			columns, rows = report.execute({"company_name": self.company})
			self.assertEqual(rows, [])
			self.assertNotIn("messaging_groups", [column["fieldname"] for column in columns])
			with self.assertRaises(frappe.PermissionError):
				self.update("first_name", "Zoe")
			result = report.update_contacts([str(self.contact.name)], "consent_sms", 1)
			self.assertEqual(list(result["errors"]), [self.contact.name])
			with self.assertRaises(frappe.PermissionError):
				self.listed(messaging_group=group.name)
		self.contact.reload()
		self.assertEqual(self.contact.consent_sms, 0)
