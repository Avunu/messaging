# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""Contacts as a spreadsheet: one row each, edited in place.

The report lists what the user may read. An edited cell is saved through the Contact document, so
its permissions and validation apply as they do on the form: numbers become E.164, duplicates go
and, where it is on, Twilio Lookup checks a new number. The row that comes back is what was stored.
"""

from typing import Any, TypedDict, cast

import frappe
from frappe import _
from frappe.utils import cint, cstr

from messaging.messaging.custom.contact import Contact, convert_to_e164

MAX_BULK = 500
MESSAGING_GROUP = "Messaging Group"

# Fields of the Contact itself, by the fieldtype their column has.
PLAIN_FIELDS = {
	"first_name": "Data",
	"last_name": "Data",
	"salutation": "Link",
	"company_name": "Data",
	"designation": "Data",
	"gender": "Link",
	"consent_sms": "Check",
	"unsubscribed": "Check",
}
# Columns that show the primary row of a child table: the table, its value and its primary flag.
PRIMARY_FIELDS = {
	"email_id": ("email_ids", "email_id", "is_primary"),
	"mobile_no": ("phone_nos", "phone", "is_primary_mobile_no"),
	"phone": ("phone_nos", "phone", "is_primary_phone"),
}
# What many contacts can share, and so can be set for all of them at once.
BULK_FIELDS = ("salutation", "company_name", "designation", "gender", "consent_sms", "unsubscribed")
ROW_FIELDS = ["name", *PLAIN_FIELDS, *PRIMARY_FIELDS]

MISSING_FILTERS: dict[str, list[Any]] = {
	"Email": ["email_id", "is", "not set"],
	"Mobile": ["mobile_no", "is", "not set"],
	"SMS Consent": ["consent_sms", "=", 0],
}


class BulkUpdateResult(TypedDict):
	"""The changed rows, and why each of the other contacts was not changed."""

	rows: list[dict[str, Any]]
	errors: dict[str, str]


def get_columns() -> list[dict[str, Any]]:
	def column(fieldname: str, label: str, width: int, **options: Any) -> dict[str, Any]:
		fieldtype = options.pop("fieldtype", PLAIN_FIELDS.get(fieldname, "Data"))
		# Aligned here, as the grid would take the phone numbers, and empty columns, for numbers.
		return {
			"fieldname": fieldname,
			"label": label,
			"fieldtype": fieldtype,
			"width": width,
			"align": "center" if fieldtype == "Check" else "left",
			**options,
		}

	# A checkbox is changed by a click on it, so its cell needs no editor.
	columns = [
		column("name", _("Contact"), 190, fieldtype="Link", options="Contact"),
		column("first_name", _("First Name"), 130, editable=True),
		column("last_name", _("Last Name"), 130, editable=True),
		column("email_id", _("Email"), 230, editable=True),
		column("mobile_no", _("Mobile"), 140, editable=True),
		column("phone", _("Phone"), 140, editable=True),
		column("consent_sms", _("SMS Consent"), 130),
		column("unsubscribed", _("Unsubscribed"), 135),
		column("company_name", _("Company"), 180, editable=True),
		column("designation", _("Designation"), 150, editable=True),
		column("salutation", _("Salutation"), 110, options="Salutation", editable=True),
		column("gender", _("Gender"), 100, options="Gender", editable=True),
	]
	if frappe.has_permission(MESSAGING_GROUP, "read"):
		columns.append(column("messaging_groups", _("Messaging Groups"), 240))
	return columns


def _groups_by_contact(contacts: list[str]) -> dict[str, list[str]]:
	"""The Messaging Groups each contact is in, of the ones the session user may read."""
	if not contacts or not frappe.has_permission(MESSAGING_GROUP, "read"):
		return {}
	members = frappe.get_all(
		"Messaging Group Member",
		filters={"parenttype": MESSAGING_GROUP, "contact": ("in", contacts)},
		fields=["contact", "parent"],
		order_by="parent asc",
	)
	if not members:
		return {}
	readable = set(
		frappe.get_list(
			MESSAGING_GROUP,
			filters={"name": ("in", list({member.parent for member in members}))},
			pluck="name",
			limit=0,
		)
	)
	groups: dict[str, list[str]] = {}
	for member in members:
		if member.parent in readable:
			groups.setdefault(member.contact, []).append(member.parent)
	return groups


def _rows(filters: list[list[Any]], or_filters: list[list[Any]] | None = None) -> list[dict[str, Any]]:
	"""The rows of the contacts that match and that the session user may read."""
	contacts = frappe.get_list(
		"Contact",
		filters=filters,
		or_filters=or_filters or [],
		fields=ROW_FIELDS,
		order_by="full_name asc, name asc",
		limit=0,
	)
	groups = _groups_by_contact([contact["name"] for contact in contacts])
	return [
		{**contact, "messaging_groups": ", ".join(groups.get(contact["name"], []))} for contact in contacts
	]


def get_data(filters: Any) -> list[dict[str, Any]]:
	conditions: list[list[Any]] = []
	if missing := MISSING_FILTERS.get(cstr(filters.missing)):
		conditions.append(missing)
	if filters.subscription in ("Subscribed", "Unsubscribed"):
		conditions.append(["unsubscribed", "=", int(filters.subscription == "Unsubscribed")])
	if filters.company_name:
		conditions.append(["company_name", "like", f"%{filters.company_name}%"])
	if filters.messaging_group:
		frappe.has_permission(MESSAGING_GROUP, "read", filters.messaging_group, throw=True)
		members = frappe.get_all(
			"Messaging Group Member",
			filters={"parenttype": MESSAGING_GROUP, "parent": filters.messaging_group},
			pluck="contact",
		)
		conditions.append(["name", "in", members or [""]])

	searched = ("full_name", "email_id", "mobile_no", "phone", "company_name")
	return _rows(
		conditions, [[field, "like", f"%{filters.search}%"] for field in searched] if filters.search else None
	)


def execute(filters: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
	return get_columns(), get_data(frappe._dict(filters or {}))


def _set_primary(contact: Contact, fieldname: str, value: str) -> None:
	"""
	Make `value` the contact's primary address or number, as typing over the cell means.

	A new value replaces the old one; one the contact has already becomes the primary, and the old
	one stays as another of its values. A number that is both the primary phone and the primary
	mobile stays in the column that was not edited.
	"""
	table, key, flag = PRIMARY_FIELDS[fieldname]
	if table == "phone_nos":
		value = convert_to_e164(value, contact.get_country_code()) or value
	else:
		value = value.lower()
	rows = contact.get(table)
	current = next((row for row in rows if row.get(flag)), None)
	existing = next((row for row in rows if row.get(key).lower() == value.lower()), None)
	if existing and existing is current:
		return

	if current:
		current.set(flag, 0)
		shared = table == "phone_nos" and (current.is_primary_phone or current.is_primary_mobile_no)
		if not shared and not existing:
			contact.remove(current)
	if existing:
		existing.set(flag, 1)
	elif value:
		# A new row, so nothing Twilio Lookup said about the old number is taken for the new one.
		contact.append(table, {key: value, flag: 1})


def _update(name: str, fieldname: str, value: Any) -> str:
	"""Set one cell of a contact and save it, as the session user."""
	# Locked, so that two cells of one row edited in quick succession are saved one after the other.
	contact = cast(Contact, frappe.get_doc("Contact", name, for_update=True))
	contact.check_permission("write")
	if fieldname in PRIMARY_FIELDS:
		_set_primary(contact, fieldname, cstr(value).strip())
	elif PLAIN_FIELDS[fieldname] == "Check":
		contact.set(fieldname, int(bool(cint(value))))
	else:
		contact.set(fieldname, cstr(value).strip())
	contact.save()
	return str(contact.name)


@frappe.whitelist(methods=["POST"])
def update_contact(contact: str, fieldname: str, value: str | int | None = None) -> dict[str, Any]:
	"""
	Save one edited cell.

	Args:
		contact: The Contact
		fieldname: The column
		value: What was typed; empty clears the cell

	Returns:
		The contact's row as it was stored; only its name for a user who may not read it
	"""
	if fieldname not in PLAIN_FIELDS and fieldname not in PRIMARY_FIELDS:
		frappe.throw(_("{0} cannot be edited here").format(fieldname))
	name = _update(contact, fieldname, value)
	rows = _rows([["name", "=", name]])
	return rows[0] if rows else {"name": name}


@frappe.whitelist(methods=["POST"])
def update_contacts(
	contacts: str | list[str], fieldname: str, value: str | int | None = None
) -> BulkUpdateResult:
	"""
	Set one column to the same value for many contacts. One that cannot be saved does not stop the rest.

	Args:
		contacts: The Contacts, as a list or JSON
		fieldname: The column, one of BULK_FIELDS
		value: What to set it to; empty clears it

	Returns:
		The rows that were changed, as stored, and the error of each contact that was not
	"""
	if fieldname not in BULK_FIELDS:
		frappe.throw(_("{0} cannot be set for several contacts at once").format(fieldname))
	names = list(dict.fromkeys(frappe.parse_json(contacts) if isinstance(contacts, str) else contacts))
	if len(names) > MAX_BULK:
		frappe.throw(_("Select at most {0} contacts").format(MAX_BULK))

	changed: list[str] = []
	errors: dict[str, str] = {}
	for name in names:
		frappe.db.savepoint("contact_spreadsheet")
		try:
			changed.append(_update(name, fieldname, value))
		except (frappe.ValidationError, frappe.PermissionError) as e:
			frappe.db.rollback(save_point="contact_spreadsheet")
			# The message goes back with the contact it is about, not as a dialog of its own.
			frappe.clear_last_message()
			errors[name] = cstr(e)
	return {"rows": _rows([["name", "in", changed]]) if changed else [], "errors": errors}
