# Copyright (c) 2025, Avunu LLC
# License: MIT. See license.txt
"""
Data retrieval functions for the Chat API.

Functions for fetching rooms, messages, and user information.
"""

import re
from datetime import datetime
from email.utils import parseaddr
from typing import Any, Literal, cast

import frappe
from frappe import _
from frappe.query_builder import DocType, Order
from frappe.query_builder.functions import Count
from frappe.utils import cint, escape_html, validate_email_address

from messaging.messaging.api.chat.attachments import message_files
from messaging.messaging.api.chat.formatting import message_text
from messaging.messaging.api.chat.helpers import (
	build_room_from_thread,
	get_user_avatar,
	get_user_status,
	involves,
	iso_datetime,
	parse_room_id,
	room_identifier,
)
from messaging.messaging.api.chat.types import (
	CurrentUser,
	Message,
	MessagesResponse,
	Recipient,
	ReplyMessage,
	Room,
	RoomFolder,
	RoomsResponse,
)
from messaging.messaging.custom.contact import convert_to_e164

# The mediums whose rooms are with a number and not an e-mail address.
PHONE_MEDIUMS = ("SMS", "Phone")


def get_current_user() -> CurrentUser:
	"""
	Get information about the currently logged-in user.

	Returns:
		CurrentUser dict with user details
	"""
	user = frappe.session.user

	User = DocType("User")
	result = (
		frappe.qb.from_(User)
		.select(User.name, User.full_name, User.user_image, User.email, User.last_active)
		.where(User.name == user)
		.limit(1)
		.run(as_dict=True)
	)

	if not result:
		frappe.throw(_("User not found"), frappe.DoesNotExistError)

	user_data = result[0]

	return {
		"_id": user_data["name"],
		"username": user_data.get("full_name") or user_data["name"],
		"avatar": get_user_avatar(user_data["name"]),
		"email": user_data.get("email", ""),
		"fullName": user_data.get("full_name") or user_data["name"],
		"status": get_user_status(user_data["name"]),
	}


def _room_communications() -> Any:
	"""The query for what a room is built from, newest first."""
	Communication = DocType("Communication")
	return (
		frappe.qb.from_(Communication)
		.select(
			Communication.name,
			Communication.subject,
			Communication.content,
			Communication.text_content,
			Communication.sender,
			Communication.sender_full_name,
			Communication.recipients,
			Communication.phone_no,
			Communication.communication_medium,
			Communication.communication_date,
			Communication.sent_or_received,
			Communication.seen,
			Communication.reference_doctype,
			Communication.reference_name,
			Communication.status,
			Communication.email_status,
			Communication.user,
		)
		.where(Communication.communication_type == "Communication")
		.orderby(Communication.communication_date, order=Order.desc)
	)


def _group_into_rooms(comms: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
	"""
	Group Communications into rooms by external party identifier.

	Args:
		comms: Rows of _room_communications, newest first

	Returns:
		What build_room_from_thread takes for each room, by room ID
	"""
	room_map: dict[str, dict[str, Any]] = {}

	for comm in comms:
		medium_type = comm.get("communication_medium", "Email")

		identifier = room_identifier(comm)
		received_email = medium_type not in ("SMS", "Phone") and comm.get("sent_or_received") == "Received"
		external_name = comm.get("sender_full_name") if received_email else None

		room_id = f"{medium_type}:{identifier}"

		if room_id not in room_map:
			room_map[room_id] = {
				**comm,
				"unread_count": 0,
				"_external_identifier": identifier,
				"_external_name": external_name,
				"_has_unreplied": False,
				"_last_received_status": None,
				# The newest message decides, so a conversation returns to the inbox when a new
				# one arrives.
				"_folder": "Archived" if comm.get("status") == "Closed" else "Inbox",
			}

		# Spam is about the sender, so one marked message is enough.
		if comm.get("email_status") == "Spam":
			room_map[room_id]["_folder"] = "Spam"

		# Track unreplied status - a room is "open" if the last received message
		# is not Replied or Closed
		if comm.get("sent_or_received") == "Received":
			status = comm.get("status") or ""
			if not room_map[room_id].get("_last_received_status"):
				room_map[room_id]["_last_received_status"] = status
				if status not in ("Replied", "Closed"):
					room_map[room_id]["_has_unreplied"] = True

		if external_name and not room_map[room_id].get("_external_name"):
			room_map[room_id]["_external_name"] = external_name

		# As get_unread_counts does: what was archived stays read when a conversation returns to
		# the inbox.
		archived = comm.get("status") == "Closed" and room_map[room_id]["_folder"] == "Inbox"
		if comm.get("sent_or_received") == "Received" and not comm.get("seen") and not archived:
			room_map[room_id]["unread_count"] = room_map[room_id].get("unread_count", 0) + 1

	return room_map


def get_rooms(
	page: int = 1,
	limit: int = 20,
	search: str = "",
	medium: str = "All",
	folder: RoomFolder = "All",
	unread: bool = False,
) -> RoomsResponse:
	"""
	Get list of chat rooms (conversation threads).

	Args:
		page: Page number for pagination (1-indexed)
		limit: Number of rooms per page
		search: Search query for filtering rooms
		medium: Filter by communication medium (Email, SMS, All)
		folder: "Inbox" leaves out archived and spam rooms, "Archived" and "Spam" list only those
		unread: Only the rooms with unread messages

	Returns:
		RoomsResponse with list of rooms and pagination info
	"""
	page = cint(page) or 1
	limit = cint(limit) or 20
	offset = (page - 1) * limit
	current_user_id = frappe.session.user

	Communication = DocType("Communication")

	base_query = _room_communications()

	if medium and medium != "All":
		base_query = base_query.where(Communication.communication_medium == medium)

	if search:
		# Fuzzy search: split query into tokens and require each token to
		# match at least one searchable field.  This means "john smith" will
		# match a communication where subject contains "john" AND sender
		# contains "smith", giving a much more flexible search experience.
		tokens = [t.strip() for t in search.split() if t.strip()]

		if tokens:
			# Also look up Contact names linked to Communication via Dynamic Link
			contact_senders: set[str] = set()
			try:
				Contact = DocType("Contact")
				contact_query = frappe.qb.from_(Contact).select(Contact.email_id, Contact.name).distinct()
				# Each token must appear somewhere in the contact name or email
				for token in tokens:
					tp = f"%{token}%"
					contact_query = contact_query.where(
						(Contact.name.like(tp))
						| (Contact.first_name.like(tp))
						| (Contact.last_name.like(tp))
						| (Contact.full_name.like(tp))
						| (Contact.email_id.like(tp))
						| (Contact.company_name.like(tp))
					)
				contact_results = contact_query.run(as_dict=True)
				for c in contact_results:
					if c.get("email_id"):
						contact_senders.add(c["email_id"])
			except Exception:
				# If Contact doctype doesn't exist or query fails, skip
				pass

			for token in tokens:
				tp = f"%{token}%"
				token_conditions = (
					(Communication.subject.like(tp))
					| (Communication.content.like(tp))
					| (Communication.text_content.like(tp))
					| (Communication.sender.like(tp))
					| (Communication.sender_full_name.like(tp))
					| (Communication.recipients.like(tp))
					| (Communication.phone_no.like(tp))
				)

				# If any contacts matched, also include communications from
				# those senders so that searching by contact name works
				if contact_senders:
					sender_conditions = [Communication.sender.like(f"%{s}%") for s in contact_senders]
					sender_criterion = sender_conditions[0]
					for sc in sender_conditions[1:]:
						sender_criterion = sender_criterion | sc
					token_conditions = token_conditions | sender_criterion

				base_query = base_query.where(token_conditions)

	room_map = _group_into_rooms(base_query.run(as_dict=True))

	if folder != "All":
		room_map = {room_id: room for room_id, room in room_map.items() if room["_folder"] == folder}
	if cint(unread):
		room_map = {room_id: room for room_id, room in room_map.items() if room["unread_count"]}

	user_id_str = str(current_user_id or "")
	all_rooms = [build_room_from_thread(thread, user_id_str) for thread in room_map.values()]

	# Sort rooms: unreplied first, then by date (most recent first)
	def get_sort_key(r: Room) -> tuple[int, float]:
		room_data = room_map.get(r.get("roomId", ""), {})
		has_unreplied = 0 if room_data.get("_has_unreplied", False) else 1

		index_val = r.get("index")
		ts = index_val.timestamp() if isinstance(index_val, datetime) else 0.0

		return (has_unreplied, -ts)

	all_rooms.sort(key=get_sort_key)

	total = len(all_rooms)
	paginated_rooms = all_rooms[offset : offset + limit]

	return {
		"rooms": paginated_rooms,
		"total": total,
		"page": page,
		"hasMore": offset + limit < total,
	}


def _find_room(medium: str, identifier: str) -> dict[str, Any] | None:
	"""The thread with an address or number, as _group_into_rooms builds it, or None."""
	Communication = DocType("Communication")
	query = _room_communications().where(Communication.communication_medium == medium)
	if medium in PHONE_MEDIUMS:
		query = query.where(Communication.phone_no == identifier)
	else:
		# The LIKE only narrows the rows: it also matches a longer address that contains this one.
		query = query.where(
			(Communication.sender == identifier) | (Communication.recipients.like(f"%{identifier}%"))
		)
	rooms = list(_group_into_rooms(query.run(as_dict=True)).values())

	wanted = identifier.lower()
	for room in rooms:
		if room["_external_identifier"].lower() == wanted:
			return room
	# A recipient can be kept with a name: `Dana <dana@example.com>`.
	for room in rooms:
		if parseaddr(room["_external_identifier"])[1].lower() == wanted:
			return room
	return None


def _valid_identifier(medium: str, identifier: str) -> str:
	"""An address or number a first message can go to, a number in E.164. Throws for any other."""
	if medium not in PHONE_MEDIUMS:
		address = validate_email_address(identifier)
		# It takes a comma-separated list too, and a room is with one address.
		if not address or "," in address:
			frappe.throw(_("{0} is not an e-mail address").format(frappe.bold(escape_html(identifier))))
		return address

	country = frappe.db.get_single_value("System Settings", "country")
	code = str(frappe.db.get_value("Country", country, "code") or "").upper() if country else ""
	number = convert_to_e164(identifier, code)
	if not number:
		frappe.throw(_("{0} is not a valid phone number").format(frappe.bold(escape_html(identifier))))
	return cast(str, number)


def get_room(room_id: str) -> Room:
	"""
	Get the room with one address or number, whichever folder it is in.

	A room with no messages yet comes without a last message: nothing is stored until one is sent.

	Args:
		room_id: The room identifier (format: medium:identifier)

	Returns:
		The Room, whose ID is the existing thread's when there is one
	"""
	parts = parse_room_id(room_id)
	medium = parts["medium"]
	identifier = (parts["identifier"] or "").strip()
	if medium not in ("Email", "SMS", "Phone", "Chat", "Other") or not identifier:
		frappe.throw(_("Invalid room ID"))
	medium = cast(str, medium)

	user = str(frappe.session.user or "")
	thread = _find_room(medium, identifier)
	if not thread:
		valid = _valid_identifier(medium, identifier)
		if valid != identifier:
			identifier = valid
			thread = _find_room(medium, identifier)
	if thread:
		return build_room_from_thread(thread, user)

	room = build_room_from_thread(
		{
			"communication_medium": medium,
			"_external_identifier": identifier,
			"phone_no": identifier if medium in PHONE_MEDIUMS else None,
		},
		user,
	)
	del room["lastMessage"]
	return room


def search_recipients(txt: str, limit: int = 10) -> list[Recipient]:
	"""
	The addresses and numbers of the contacts that match, to start a conversation with.

	Args:
		txt: Part of a name, company, e-mail address or number
		limit: The most contacts to look up

	Returns:
		One Recipient for each address and number of each contact the session user may read
	"""
	txt = txt.strip()
	if not txt or not frappe.has_permission("Contact", "read"):
		return []

	like = f"%{txt}%"
	matches: set[str] = set(
		frappe.get_all("Contact Email", filters={"email_id": ("like", like)}, pluck="parent", limit=200)
	)
	# Numbers are kept as +12025550134 and typed as (202) 555-0134.
	digits = re.sub(r"\D", "", txt)
	if len(digits) >= 3:
		matches.update(
			frappe.get_all(
				"Contact Phone", filters={"phone": ("like", f"%{digits}%")}, pluck="parent", limit=200
			)
		)
	or_filters: list[list[Any]] = [["full_name", "like", like], ["company_name", "like", like]]
	if matches:
		or_filters.append(["name", "in", list(matches)])
	contacts = frappe.get_list(
		"Contact",
		or_filters=or_filters,
		fields=["name", "full_name"],
		order_by="full_name asc, name asc",
		limit=min(cint(limit) or 10, 50),
	)

	names = [contact.name for contact in contacts]
	if not names:
		return []
	emails = frappe.get_all(
		"Contact Email",
		filters={"parent": ("in", names), "parenttype": "Contact"},
		fields=["parent", "email_id as address"],
		order_by="is_primary desc, idx asc",
	)
	phones = frappe.get_all(
		"Contact Phone",
		filters={"parent": ("in", names), "parenttype": "Contact"},
		fields=["parent", "phone as address"],
		order_by="is_primary_mobile_no desc, idx asc",
	)
	return [
		{
			"roomId": f"{medium}:{row.address}",
			"medium": medium,
			"address": row.address,
			"name": contact.full_name or contact.name,
		}
		for contact in contacts
		for medium, rows in (("Email", emails), ("SMS", phones))
		for row in rows
		if row.parent == contact.name and row.address
	]


def get_messages(
	room_id: str,
	page: int = 1,
	limit: int = 50,
	before_id: str = "",
) -> MessagesResponse:
	"""
	Get messages for a specific room (conversation thread).

	Args:
		room_id: The room identifier (format: medium:identifier)
		page: Page number for pagination (1-indexed)
		limit: Number of messages per page
		before_id: Get messages before this message ID (for infinite scroll)

	Returns:
		MessagesResponse with list of messages and pagination info
	"""
	page = cint(page) or 1
	limit = cint(limit) or 50
	current_user_id: str = str(frappe.session.user or "")

	room_parts = parse_room_id(room_id)
	medium = room_parts.get("medium")
	identifier = room_parts.get("identifier")

	if not medium or not identifier:
		return {"messages": [], "total": 0, "page": page, "hasMore": False}

	Communication = DocType("Communication")

	query = (
		frappe.qb.from_(Communication)
		.select(
			Communication.name,
			Communication.subject,
			Communication.content,
			Communication.text_content,
			Communication.sender,
			Communication.sender_full_name,
			Communication.recipients,
			Communication.phone_no,
			Communication.communication_medium,
			Communication.communication_date,
			Communication.sent_or_received,
			Communication.seen,
			Communication.status,
			Communication.delivery_status,
			Communication.reference_doctype,
			Communication.reference_name,
			Communication.has_attachment,
			Communication.in_reply_to,
			Communication.user,
		)
		.where(Communication.communication_type == "Communication")
		.where(Communication.communication_medium == medium)
	)

	if medium in ("SMS", "Phone"):
		query = query.where(Communication.phone_no == identifier)
	else:
		query = query.where(
			(Communication.sender == identifier) | (Communication.recipients.like(f"%{identifier}%"))
		)

	query = query.orderby(Communication.communication_date, order=Order.asc)

	# The LIKE above also matches a longer address that contains this one.
	all_messages = [comm for comm in query.run(as_dict=True) if involves(comm, identifier)]
	total = len(all_messages)

	# Build message objects
	messages: list[Message] = []
	user_name_cache: dict[str, str] = {}

	def get_user_display_name(user_email: str) -> str:
		if not user_email:
			return ""
		if user_email in user_name_cache:
			return user_name_cache[user_email]
		full_name = frappe.db.get_value("User", user_email, "full_name")
		display_name = str(full_name) if full_name else user_email
		user_name_cache[user_email] = display_name
		return display_name

	for idx, comm in enumerate(all_messages):
		if comm.get("sent_or_received") == "Sent":
			sender_id: str = str(comm.get("user") or comm.get("sender") or current_user_id or "")
		else:
			if medium in ("SMS", "Phone"):
				sender_id = str(comm.get("phone_no") or identifier or "")
			else:
				sender_id = str(comm.get("sender") or identifier or "")

		# Get attachments
		files = message_files(comm["name"]) if comm.get("has_attachment") else []

		comm_date = comm.get("communication_date")
		date_str = comm_date.strftime("%d %b %Y") if comm_date else ""
		time_str = comm_date.strftime("%-I:%M %p") if comm_date else ""

		subject = comm.get("subject", "")
		content = message_text(comm.get("text_content"), comm.get("content"), subject, medium)

		# Handle reply
		reply_message = None
		if comm.get("in_reply_to"):
			reply_comm = (
				frappe.qb.from_(Communication)
				.select(
					Communication.name,
					Communication.content,
					Communication.text_content,
					Communication.sender,
					Communication.sender_full_name,
					Communication.sent_or_received,
					Communication.communication_date,
				)
				.where(Communication.name == comm["in_reply_to"])
				.limit(1)
				.run(as_dict=True)
			)

			if reply_comm:
				reply_content = message_text(
					reply_comm[0].get("text_content"), reply_comm[0].get("content"), None, medium
				)

				reply_sender = str(reply_comm[0].get("sender") or "")
				if not reply_sender:
					if reply_comm[0].get("sent_or_received") == "Received":
						reply_sender = identifier or ""
					else:
						reply_sender = current_user_id

				reply_message = {
					"_id": reply_comm[0]["name"],
					"content": reply_content[:200],
					"senderId": reply_sender,
					"username": reply_comm[0].get("sender_full_name") or reply_sender,
					"createdAt": iso_datetime(reply_comm[0].get("communication_date")),
				}

		comm_name = str(comm.get("name", ""))

		if comm.get("sent_or_received") == "Sent":
			username = get_user_display_name(sender_id)
		else:
			username = str(comm.get("sender_full_name") or sender_id)

		comm_medium = cast(
			Literal["Email", "SMS", "Phone", "Chat", "Other"], str(comm.get("communication_medium", "Email"))
		)
		sent_or_recv = cast(Literal["Sent", "Received"], str(comm.get("sent_or_received", "Received")))

		message: Message = {
			"_id": comm_name,
			"senderId": sender_id,
			"indexId": idx,
			"content": content,
			"username": username,
			"avatar": get_user_avatar(sender_id if "@" in sender_id else None),
			"date": date_str,
			"timestamp": time_str,
			"createdAt": iso_datetime(comm_date),
			"system": False,
			"saved": True,
			"distributed": comm.get("delivery_status") in ("Sent", "Opened", "Read"),
			"seen": bool(comm.get("seen")),
			"deleted": False,
			"edited": False,
			"failure": comm.get("delivery_status") in ("Bounced", "Error", "Rejected"),
			"disableActions": False,
			"disableReactions": True,
			"files": files,
			"communicationName": comm_name,
			"communicationMedium": comm_medium,
			"sentOrReceived": sent_or_recv,
			"subject": comm.get("subject"),
			"referenceDoctype": comm.get("reference_doctype"),
			"referenceName": comm.get("reference_name"),
		}

		if reply_message:
			message["replyMessage"] = cast(ReplyMessage, reply_message)

		messages.append(message)

	# Paginate
	start_idx = max(0, len(messages) - (page * limit))
	end_idx = len(messages) - ((page - 1) * limit)
	paginated_messages = messages[start_idx:end_idx]

	return {
		"messages": paginated_messages,
		"total": total,
		"page": page,
		"hasMore": start_idx > 0,
	}


def get_unread_counts() -> dict[str, int]:
	"""
	Count the unread messages of each medium, archived and spam ones left out.

	Returns:
		The unread messages by communication medium, for the mediums that have any
	"""
	Communication = DocType("Communication")

	rows = (
		frappe.qb.from_(Communication)
		.select(Communication.communication_medium, Count(Communication.name))
		.where(Communication.communication_type == "Communication")
		.where(Communication.sent_or_received == "Received")
		.where(Communication.seen == 0)
		.where(Communication.status.isnull() | (Communication.status != "Closed"))
		.where(Communication.email_status.isnull() | (Communication.email_status != "Spam"))
		.groupby(Communication.communication_medium)
		.run()
	)

	return {medium or "Other": count for medium, count in rows}


def get_unread_count() -> int:
	"""
	Get total count of unread messages across all rooms, archived and spam ones left out.

	Returns:
		Total unread message count
	"""
	return sum(get_unread_counts().values())
