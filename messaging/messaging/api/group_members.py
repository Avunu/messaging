# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""What the group members editor on the Email Group and Messaging Group forms reads and changes.

An Email Group's members are its Email Group Member records, one per address. A Messaging
Group's are Contacts, in its `members` table. Both are listed and changed here in one shape, so
one editor (islands/src/group_members) serves both forms.
"""

from email.utils import getaddresses
from typing import Any, Literal, TypedDict, cast

import frappe
from frappe import _
from frappe.email.doctype.email_group.email_group import send_welcome_email
from frappe.utils import cint, validate_email_address

from messaging.messaging.doctype.messaging_group.messaging_group import MessagingGroup

GroupDoctype = Literal["Email Group", "Messaging Group"]
MemberStatus = Literal["All", "Subscribed", "Unsubscribed"]

EMAIL_GROUP = "Email Group"
MESSAGING_GROUP = "Messaging Group"
MAX_PAGE = 100
CONTACT_FIELDS = ["name", "full_name", "email_id", "mobile_no", "unsubscribed"]


class Member(TypedDict):
	"""One row of the editor. `id` is what remove_members and set_unsubscribed take."""

	id: str
	title: str
	email: str | None
	phone: str | None
	contact: str | None
	unsubscribed: bool


class MembersResponse(TypedDict):
	members: list[Member]
	# How many members match the search and the status, and how many the group has.
	matching: int
	total: int
	unsubscribed: int
	# The Messaging Group that adds to this Email Group, or the Email Group this one adds to.
	linked_group: str | None


class ChangeResponse(TypedDict):
	"""What a change did. `total` is the group's member count after it."""

	changed: int
	skipped: int
	# What was pasted that is no address or, for a Messaging Group, is no contact's.
	unknown: list[str]
	total: int


def _check(doctype: str, name: str, ptype: str) -> None:
	"""Throw unless `doctype` is a group and the session user may `ptype` this one."""
	if doctype not in (EMAIL_GROUP, MESSAGING_GROUP):
		frappe.throw(_("{0} has no members to edit").format(_(doctype)))
	frappe.has_permission(doctype, ptype, name, throw=True)


def _as_list(value: str | list[str] | None) -> list[str]:
	"""A list argument as the desk sends it: a list, or JSON."""
	parsed = frappe.parse_json(value) if isinstance(value, str) else value
	return [str(item) for item in parsed or []]


def _readable_contacts(filters: dict[str, Any], **kwargs: Any) -> list[dict[str, Any]]:
	"""The Contacts matching `filters` that the session user may read."""
	if not frappe.has_permission("Contact", "read"):
		return []
	return frappe.get_list("Contact", filters=filters, fields=CONTACT_FIELDS, **kwargs)


def _contact_search(txt: str) -> dict[str, Any]:
	like = ("like", f"%{txt}%")
	return {"full_name": like, "email_id": like, "mobile_no": like, "company_name": like}


def _member_contacts(name: str) -> list[str]:
	return frappe.get_all("Messaging Group Member", filters={"parent": name}, pluck="contact")


def _count(doctype: str, filters: dict[str, Any], or_filters: Any) -> int:
	"""How many records match, for `or_filters` too, which `frappe.db.count` does not take."""
	(row,) = frappe.get_all(
		doctype, filters=filters, or_filters=or_filters, fields=[{"COUNT": "*", "as": "matching"}]
	)
	return cint(row.matching)


def _readable_group(doctype: str, name: Any) -> str | None:
	"""The name of a linked group, for a user who may read it."""
	return str(name) if name and frappe.has_permission(doctype, "read", str(name)) else None


def _total(doctype: str, name: str) -> int:
	if doctype == EMAIL_GROUP:
		return frappe.db.count("Email Group Member", {"email_group": name})
	return frappe.db.count("Messaging Group Member", {"parent": name})


def _email_group_members(
	name: str, search: str, status: MemberStatus, limits: dict[str, int]
) -> MembersResponse:
	filters: dict[str, Any] = {"email_group": name}
	if status != "All":
		filters["unsubscribed"] = int(status == "Unsubscribed")

	# A name is on the Contact, so find the addresses of the contacts it matches too.
	or_filters: list[list[Any]] = []
	if search:
		contacts = _readable_contacts(
			{"email_id": ("is", "set")}, or_filters=_contact_search(search), limit=0
		)
		or_filters = [["email", "like", f"%{search}%"]]
		if contacts:
			or_filters.append(["email", "in", [c["email_id"] for c in contacts]])

	rows = frappe.get_all(
		"Email Group Member",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "email", "unsubscribed"],
		order_by="email asc",
		**limits,
	)
	matching = _count("Email Group Member", filters, or_filters)
	by_email = {
		c["email_id"].lower(): c
		for c in _readable_contacts({"email_id": ("in", [r.email for r in rows])}, limit=0)
	}

	members: list[Member] = []
	for row in rows:
		contact = by_email.get(row.email.lower(), {})
		members.append(
			{
				"id": str(row.name),
				"title": contact.get("full_name") or row.email,
				"email": row.email,
				"phone": contact.get("mobile_no"),
				"contact": contact.get("name"),
				"unsubscribed": bool(row.unsubscribed),
			}
		)

	return {
		"members": members,
		"matching": matching,
		"total": _total(EMAIL_GROUP, name),
		"unsubscribed": frappe.db.count("Email Group Member", {"email_group": name, "unsubscribed": 1}),
		"linked_group": _readable_group(
			MESSAGING_GROUP, frappe.db.get_value(MESSAGING_GROUP, {"email_group": name})
		),
	}


def _messaging_group_members(
	name: str, search: str, status: MemberStatus, limits: dict[str, int]
) -> MembersResponse:
	in_group: dict[str, Any] = {"name": ("in", _member_contacts(name))}
	filters = dict(in_group)
	if status != "All":
		filters["unsubscribed"] = int(status == "Unsubscribed")
	or_filters = _contact_search(search) if search else {}

	# Whoever may read the group sees who is in it, as its members field shows them. How to reach
	# them is the Contact's, so that is left out for a user who may not read it.
	rows = frappe.get_all(
		"Contact",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "full_name", "unsubscribed"],
		order_by="full_name asc, name asc",
		**limits,
	)
	matching = _count("Contact", filters, or_filters)
	readable = {c["name"]: c for c in _readable_contacts({"name": ("in", [r.name for r in rows])}, limit=0)}

	members: list[Member] = [
		{
			"id": str(row.name),
			"title": row.full_name or row.name,
			"email": readable.get(row.name, {}).get("email_id"),
			"phone": readable.get(row.name, {}).get("mobile_no"),
			"contact": str(row.name),
			"unsubscribed": bool(row.unsubscribed),
		}
		for row in rows
	]
	return {
		"members": members,
		"matching": matching,
		"total": _total(MESSAGING_GROUP, name),
		"unsubscribed": frappe.db.count("Contact", {**in_group, "unsubscribed": 1}),
		"linked_group": _readable_group(
			EMAIL_GROUP, frappe.db.get_value(MESSAGING_GROUP, name, "email_group")
		),
	}


@frappe.whitelist()
def get_members(
	doctype: GroupDoctype,
	name: str,
	search: str = "",
	status: MemberStatus = "All",
	start: int = 0,
	page_length: int = 20,
) -> MembersResponse:
	"""
	One page of a group's members.

	Args:
		doctype: The group's DocType
		name: The group
		search: Text to find in a member's name, address, number or company
		status: List only members who are, or are not, unsubscribed
		start: How many members to skip
		page_length: How many to return, at most MAX_PAGE

	Returns:
		The members and the group's counts
	"""
	_check(doctype, name, "read")
	limits = {"offset": cint(start), "limit": min(cint(page_length) or 20, MAX_PAGE)}
	list_members = _email_group_members if doctype == EMAIL_GROUP else _messaging_group_members
	return list_members(name, search.strip(), status, limits)


@frappe.whitelist()
def search_contacts(doctype: GroupDoctype, name: str, txt: str) -> list[Member]:
	"""
	Contacts to offer for a group: the ones that match `txt` and are not in it yet.

	Args:
		doctype: The group's DocType
		name: The group
		txt: Text to find in a contact's name, address, number or company

	Returns:
		Up to 10 contacts; an Email Group is offered only those with an address
	"""
	_check(doctype, name, "write")
	txt = txt.strip()
	if not txt:
		return []

	if doctype == EMAIL_GROUP:
		present = frappe.get_all("Email Group Member", filters={"email_group": name}, pluck="email")
		filters: dict[str, Any] = {"email_id": ("not in", ["", *present])}
	else:
		filters = {"name": ("not in", ["", *_member_contacts(name)])}

	contacts = _readable_contacts(
		filters, or_filters=_contact_search(txt), order_by="full_name asc", limit=10
	)
	return [
		{
			"id": contact["name"],
			"title": contact["full_name"] or contact["name"],
			"email": contact["email_id"],
			"phone": contact["mobile_no"],
			"contact": contact["name"],
			"unsubscribed": bool(contact["unsubscribed"]),
		}
		for contact in contacts
	]


def _addresses(text: str) -> tuple[list[str], list[str]]:
	"""
	The e-mail addresses in pasted text, and what in it is not one.

	Takes addresses apart by comma, semicolon or line, with or without a name ("Ann <a@b.c>").
	"""
	valid: dict[str, None] = {}
	invalid: list[str] = []
	for part in text.replace(";", "\n").replace(",", "\n").split("\n"):
		if not (part := part.strip()):
			continue
		address = getaddresses([part])[0][1]
		if address and validate_email_address(address):
			valid[address.lower()] = None
		else:
			invalid.append(part)
	return list(valid), invalid


def _add_to_email_group(
	name: str, contacts: list[dict[str, Any]], addresses: list[str], unknown: list[str]
) -> ChangeResponse:
	# A contact who unsubscribed stays so in a group they are added to, pasted or chosen. This reads
	# contacts the user may not: sending to someone who opted out is worse than showing that they did.
	known = {
		c.email_id.lower(): cint(c.unsubscribed)
		for c in frappe.get_all(
			"Contact", filters={"email_id": ("in", addresses)}, fields=["email_id", "unsubscribed"]
		)
	}
	wanted = {address: known.get(address, 0) for address in addresses}
	wanted.update({c["email_id"].lower(): cint(c["unsubscribed"]) for c in contacts if c["email_id"]})
	present = {
		str(email).lower()
		for email in frappe.get_all("Email Group Member", filters={"email_group": name}, pluck="email")
	}

	template = frappe.db.get_value(EMAIL_GROUP, name, "welcome_email_template")
	welcome_email = frappe.get_doc("Email Template", str(template)) if template else None
	new = {email: unsubscribed for email, unsubscribed in wanted.items() if email not in present}
	for email, unsubscribed in new.items():
		frappe.get_doc(
			{
				"doctype": "Email Group Member",
				"email_group": name,
				"email": email,
				"unsubscribed": unsubscribed,
			}
		).insert()
		if not unsubscribed:
			send_welcome_email(welcome_email, email, name)

	return {
		"changed": len(new),
		"skipped": len(wanted) - len(new),
		"unknown": unknown,
		"total": _total(EMAIL_GROUP, name),
	}


def _add_to_messaging_group(
	name: str, contacts: list[dict[str, Any]], addresses: list[str], unknown: list[str]
) -> ChangeResponse:
	wanted = dict.fromkeys(str(contact["name"]) for contact in contacts)
	owners: dict[str, str] = {}
	for row in frappe.get_all(
		"Contact Email", filters={"email_id": ("in", addresses)}, fields=["email_id", "parent"]
	):
		owners.setdefault(row.email_id.lower(), row.parent)
	readable = {c["name"] for c in _readable_contacts({"name": ("in", list(owners.values()))}, limit=0)}
	for address in addresses:
		if (owner := owners.get(address)) in readable:
			wanted[str(owner)] = None
		else:
			unknown.append(address)

	group = cast(MessagingGroup, frappe.get_doc(MESSAGING_GROUP, name))
	present = {member.contact for member in group.members}
	new = [contact for contact in wanted if contact not in present]
	for contact in new:
		group.append("members", {"contact": contact})
	if new:
		group.save()

	return {
		"changed": len(new),
		"skipped": len(wanted) - len(new),
		"unknown": unknown,
		"total": len(group.members),
	}


@frappe.whitelist(methods=["POST"])
def add_members(
	doctype: GroupDoctype, name: str, contacts: str | list[str] | None = None, emails: str = ""
) -> ChangeResponse:
	"""
	Add contacts and pasted addresses to a group.

	Args:
		doctype: The group's DocType
		name: The group
		contacts: Contact names, as a list or JSON
		emails: Addresses, separated by commas, semicolons or lines. A Messaging Group holds
			contacts, so each address there adds the contact it belongs to

	Returns:
		How many were added, how many were in the group already, and what was not recognised
	"""
	_check(doctype, name, "write")
	chosen = _readable_contacts({"name": ("in", _as_list(contacts))}, limit=0)
	addresses, unknown = _addresses(emails)
	if doctype == EMAIL_GROUP:
		return _add_to_email_group(name, chosen, addresses, unknown)
	return _add_to_messaging_group(name, chosen, addresses, unknown)


def _own_email_members(name: str, ids: set[str]) -> list[str]:
	"""The ones of `ids` that are members of this Email Group, and not of another."""
	return frappe.get_all(
		"Email Group Member", filters={"email_group": name, "name": ("in", list(ids))}, pluck="name"
	)


@frappe.whitelist(methods=["POST"])
def remove_members(doctype: GroupDoctype, name: str, ids: str | list[str]) -> ChangeResponse:
	"""
	Take members out of a group. Their contacts stay.

	Args:
		doctype: The group's DocType
		name: The group
		ids: The members' ids as get_members gives them, as a list or JSON

	Returns:
		How many were removed
	"""
	_check(doctype, name, "write")
	wanted = set(_as_list(ids))

	if doctype == EMAIL_GROUP:
		rows = _own_email_members(name, wanted)
		for row in rows:
			frappe.delete_doc("Email Group Member", row)
		removed = len(rows)
	else:
		group = cast(MessagingGroup, frappe.get_doc(MESSAGING_GROUP, name))
		kept = [member for member in group.members if member.contact not in wanted]
		removed = len(group.members) - len(kept)
		if removed:
			group.members = kept
			group.save()

	return {"changed": removed, "skipped": 0, "unknown": [], "total": _total(doctype, name)}


@frappe.whitelist(methods=["POST"])
def set_unsubscribed(name: str, ids: str | list[str], unsubscribed: bool) -> ChangeResponse:
	"""
	Unsubscribe members of an Email Group, or subscribe them again.

	Only an Email Group has this: a Messaging Group's member is a Contact, whose own
	"Unsubscribed" counts for every group.

	Args:
		name: The Email Group
		ids: The members' ids as get_members gives them, as a list or JSON
		unsubscribed: Whether they are to be unsubscribed

	Returns:
		How many were changed
	"""
	_check(EMAIL_GROUP, name, "write")
	value = int(frappe.utils.sbool(unsubscribed))
	rows = _own_email_members(name, set(_as_list(ids)))
	for row in rows:
		member = frappe.get_doc("Email Group Member", row)
		member.set("unsubscribed", value)
		member.save()
	return {"changed": len(rows), "skipped": 0, "unknown": [], "total": _total(EMAIL_GROUP, name)}
