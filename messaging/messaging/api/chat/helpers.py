# Copyright (c) 2025, Avunu LLC
# License: MIT. See license.txt
"""
Helper utilities for the Chat API.

Shared functions used across retrieve, send, and formatting modules.
"""

from datetime import datetime, timedelta
from email.utils import getaddresses
from typing import Any
from zoneinfo import ZoneInfo

import frappe
from frappe.permissions import get_role_permissions
from frappe.query_builder import DocType, Order
from frappe.utils import get_datetime, get_system_timezone, get_url, now_datetime

from messaging.messaging.api.chat.types import LastMessage, Room, RoomUser, UserStatus


def has_unrestricted_permission(ptype: str, user: str | None = None) -> bool:
	"""Whether `user` may `ptype` every Communication, not only the ones they own.

	frappe grants the "All" role read and delete on the Communications a user owns, so a
	doctype-level frappe.has_permission is true for every user. The chat lists and changes
	the whole site's conversations, so it needs a role that has `ptype` without "if owner"
	(System Manager, or Inbox User for read, create and delete).
	"""
	perms = get_role_permissions("Communication", user=user)
	return bool(perms.get(ptype)) and ptype not in perms.get("if_owner", {})


def get_user_avatar(user: str | None) -> str:
	"""
	Get avatar URL for a user.

	Args:
		user: The user ID or email

	Returns:
		URL to the user's avatar or a default gravatar
	"""
	if not user:
		return f"{get_url()}/assets/frappe/images/default-avatar.png"

	User = DocType("User")
	result = frappe.qb.from_(User).select(User.user_image).where(User.name == user).limit(1).run(as_dict=True)

	if result and result[0].get("user_image"):
		image = result[0]["user_image"]
		if image.startswith("http"):
			return image
		return f"{get_url()}{image}"

	return f"{get_url()}/assets/frappe/images/default-avatar.png"


def get_user_status(user: str | None) -> UserStatus:
	"""
	Get online/offline status for a user.

	Args:
		user: The user ID or email

	Returns:
		UserStatus dict with state and lastChanged
	"""
	if not user:
		return {"state": "offline", "lastChanged": ""}

	User = DocType("User")
	result = (
		frappe.qb.from_(User).select(User.last_active).where(User.name == user).limit(1).run(as_dict=True)
	)

	if result and result[0].get("last_active"):
		last_active = get_datetime(result[0]["last_active"])
		if last_active is None:
			return {"state": "offline", "lastChanged": ""}
		# Consider online if active in last 5 minutes
		if last_active > now_datetime() - timedelta(minutes=5):
			return {
				"state": "online",
				"lastChanged": last_active.strftime("%Y-%m-%d %H:%M:%S"),
			}
		return {
			"state": "offline",
			"lastChanged": last_active.strftime("%Y-%m-%d %H:%M:%S"),
		}

	return {"state": "offline", "lastChanged": ""}


def format_room_id(
	medium: str, identifier: str, reference_doctype: str | None = None, reference_name: str | None = None
) -> str:
	"""
	Generate a unique room ID from communication details.

	Args:
		medium: Communication medium (Email, SMS, etc.)
		identifier: Phone number or email address
		reference_doctype: Linked document type
		reference_name: Linked document name

	Returns:
		Unique room identifier string
	"""
	base = f"{medium}:{identifier}"
	if reference_doctype and reference_name:
		base = f"{base}:{reference_doctype}:{reference_name}"
	return base


def parse_room_id(room_id: str) -> dict[str, str | None]:
	"""
	Parse a room ID back into its components.

	Args:
		room_id: The room identifier string
		Format: medium:identifier

	Returns:
		Dict with medium, identifier
	"""
	parts = room_id.split(":")
	result: dict[str, str | None] = {
		"medium": parts[0] if len(parts) > 0 else None,
		"identifier": parts[1] if len(parts) > 1 else None,
		"reference_doctype": parts[2] if len(parts) > 2 else None,
		"reference_name": parts[3] if len(parts) > 3 else None,
	}
	return result


def room_identifier(comm: dict[str, Any]) -> str:
	"""
	The address or number that says which conversation a Communication belongs to.

	A received message belongs to its sender, a sent one to its first recipient, and an SMS or
	call to its number. The room list groups by this, and every action on a room uses it too, so
	an action changes the messages the room was built from and no others.

	Args:
		comm: Row with communication_medium, phone_no, sent_or_received, sender and recipients

	Returns:
		The identifier, or an empty string
	"""
	if comm.get("communication_medium") in ("SMS", "Phone"):
		return comm.get("phone_no") or ""
	if comm.get("sent_or_received") == "Received":
		return comm.get("sender") or ""
	return (comm.get("recipients") or "").split(",")[0].strip()


def involves(comm: dict[str, Any], identifier: str) -> bool:
	"""
	Whether a Communication was sent by, or to, exactly `identifier`.

	Args:
		comm: Row with communication_medium, phone_no, sender and recipients
		identifier: Phone number or email address

	Returns:
		True for the number's messages, or for an email that names the address
	"""
	if comm.get("communication_medium") in ("SMS", "Phone"):
		return comm.get("phone_no") == identifier
	fields = [comm.get("sender") or "", comm.get("recipients") or ""]
	addresses = {address.lower() for _name, address in getaddresses(fields)}
	wanted = {address.lower() for _name, address in getaddresses([identifier])}
	return bool(addresses & wanted)


def get_room_communications(room_id: str) -> list[dict[str, Any]]:
	"""
	The Communications a room is built from, newest first.

	Args:
		room_id: The room identifier (format: medium:identifier)

	Returns:
		Rows with name, seen, status, email_status and the fields room_identifier reads
	"""
	room = parse_room_id(room_id)
	medium, identifier = room["medium"], room["identifier"]
	if not medium or not identifier:
		return []

	Communication = DocType("Communication")
	query = (
		frappe.qb.from_(Communication)
		.select(
			Communication.name,
			Communication.communication_medium,
			Communication.phone_no,
			Communication.sent_or_received,
			Communication.sender,
			Communication.recipients,
			Communication.seen,
			Communication.status,
			Communication.email_status,
		)
		.where(Communication.communication_type == "Communication")
		.where(Communication.communication_medium == medium)
		.orderby(Communication.communication_date, order=Order.desc)
	)
	if medium in ("SMS", "Phone"):
		query = query.where(Communication.phone_no == identifier)
	else:
		# The LIKE only narrows the rows: it also matches a longer address that contains this one.
		query = query.where(
			(Communication.sender == identifier) | (Communication.recipients.like(f"%{identifier}%"))
		)

	wanted = identifier.lower()
	return [row for row in query.run(as_dict=True) if room_identifier(row).lower() == wanted]


def iso_datetime(value: datetime | None) -> str:
	"""
	A Communication's date as ISO 8601 with its UTC offset.

	Frappe stores datetimes in the site's time zone without saying so; the browser needs the
	offset to show the time in the reader's own.
	"""
	if not value:
		return ""
	return value.replace(tzinfo=ZoneInfo(get_system_timezone())).isoformat()


def get_contact_from_identifier(medium: str, identifier: str) -> dict[str, Any] | None:
	"""
	Look up contact information from phone/email.

	Args:
		medium: Communication medium (Email, SMS)
		identifier: Phone number or email address

	Returns:
		Contact dict or None if not found
	"""
	Contact = DocType("Contact")

	if medium == "SMS" or medium == "Phone":
		ContactPhone = DocType("Contact Phone")
		result = (
			frappe.qb.from_(Contact)
			.join(ContactPhone)
			.on(Contact.name == ContactPhone.parent)
			.select(
				Contact.name,
				Contact.full_name,
				Contact.image,
				Contact.user,
				Contact.email_id,
			)
			.where(ContactPhone.phone == identifier)
			.limit(1)
			.run(as_dict=True)
		)
	else:
		ContactEmail = DocType("Contact Email")
		result = (
			frappe.qb.from_(Contact)
			.join(ContactEmail)
			.on(Contact.name == ContactEmail.parent)
			.select(
				Contact.name,
				Contact.full_name,
				Contact.image,
				Contact.user,
				Contact.email_id,
			)
			.where(ContactEmail.email_id == identifier)
			.limit(1)
			.run(as_dict=True)
		)

	return result[0] if result else None


def build_room_from_thread(thread: dict[str, Any], current_user_id: str) -> Room:
	"""
	Build a Room object from a communication thread.

	Args:
		thread: Thread data from database query
		current_user_id: Current user's ID

	Returns:
		Room dict as types.py describes it
	"""
	medium = thread.get("communication_medium", "Email")

	# Get the external party identifier from the thread data
	identifier = thread.get("_external_identifier") or ""

	# Build simple room ID: just medium:identifier
	room_id = f"{medium}:{identifier}"

	# Get contact info for the external party
	contact = get_contact_from_identifier(medium, identifier)

	# Build room name
	if contact:
		room_name = contact.get("full_name") or contact.get("name") or identifier
		avatar = get_user_avatar(contact.get("user"))
		contact_name = contact.get("name")
	else:
		room_name = thread.get("_external_name") or thread.get("sender_full_name") or identifier or "Unknown"
		avatar = get_user_avatar(None)
		contact_name = None

	# Build users list
	users: list[RoomUser] = [
		{
			"_id": current_user_id,
			"username": frappe.get_value("User", current_user_id, "full_name") or current_user_id,
			"avatar": get_user_avatar(current_user_id),
			"status": get_user_status(current_user_id),
		}
	]

	# Build status text showing medium and address
	status_text = f"{medium}: {identifier}" if identifier else medium

	if contact and contact.get("user"):
		users.append(
			{
				"_id": contact["user"],
				"username": contact.get("full_name", identifier),
				"avatar": get_user_avatar(contact.get("user")),
				"status": {"state": "offline", "lastChanged": status_text},
			}
		)
	else:
		users.append(
			{
				"_id": identifier,
				"username": thread.get("sender_full_name") or identifier,
				"avatar": avatar,
				"status": {"state": "offline", "lastChanged": status_text},
			}
		)

	# Build last message
	if medium == "Email":
		last_message_content = thread.get("subject", "") or "(No subject)"
	else:
		from frappe.utils import strip_html_tags

		raw_content = thread.get("text_content") or thread.get("content", "")
		if "<" in raw_content and ">" in raw_content:
			raw_content = strip_html_tags(raw_content)
		last_message_content = raw_content[:100] if raw_content else "(No content)"

	if thread.get("sent_or_received") == "Received":
		last_message_sender = thread.get("sender", identifier)
	else:
		last_message_sender = thread.get("user") or thread.get("sender") or current_user_id

	# Check if this room has unreplied messages (for visual indicator)
	has_unreplied = thread.get("_has_unreplied", False)

	last_message: LastMessage = {
		"name": str(thread.get("name") or ""),
		"content": last_message_content,
		"senderId": last_message_sender,
		"timestamp": thread.get("communication_date", "").strftime("%-m/%-d/%y %-I:%M %p")
		if thread.get("communication_date")
		else "",
		"createdAt": iso_datetime(thread.get("communication_date")),
		"seen": bool(thread.get("seen")),
		"new": not bool(thread.get("seen")) and thread.get("sent_or_received") == "Received",
	}

	room: Room = {
		"roomId": room_id,
		"roomName": room_name,
		"avatar": avatar,
		"users": users,
		"unreadCount": thread.get("unread_count", 0),
		"index": thread.get("communication_date", datetime.now()),
		"lastMessage": last_message,
		"typingUsers": [],
		"communicationMedium": medium,
		"contactName": contact_name,
		"phoneNo": thread.get("phone_no"),
		"emailId": identifier if "@" in identifier else None,
		"referenceDoctype": None,
		"referenceName": None,
		"hasUnreplied": has_unreplied,  # Add unreplied status to room
	}

	return room
