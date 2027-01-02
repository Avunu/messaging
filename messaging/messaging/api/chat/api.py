# Copyright (c) 2025, Avunu LLC
# License: MIT. See license.txt
"""
Chat API endpoints for Frappe Communications.

This module provides whitelisted API endpoints for the chat front end,
enabling a chat-like interface for email and SMS communications.

The implementation is split across several modules:
- helpers.py: Shared utility functions
- formatting.py: Content parsing and formatting
- retrieve.py: Data retrieval (rooms, messages, users)
- send.py: Message sending and status updates
"""

import re
from typing import Any

import frappe
from frappe import _
from frappe.realtime import get_doctype_room

from messaging.messaging.api.chat.helpers import has_unrestricted_permission
from messaging.messaging.api.chat.retrieve import get_current_user as _get_current_user
from messaging.messaging.api.chat.retrieve import get_messages as _get_messages
from messaging.messaging.api.chat.retrieve import get_room as _get_room
from messaging.messaging.api.chat.retrieve import get_rooms as _get_rooms
from messaging.messaging.api.chat.retrieve import get_unread_count as _get_unread_count
from messaging.messaging.api.chat.retrieve import get_unread_counts as _get_unread_counts
from messaging.messaging.api.chat.retrieve import search_recipients as _search_recipients
from messaging.messaging.api.chat.send import archive_room as _archive_room
from messaging.messaging.api.chat.send import delete_message as _delete_message
from messaging.messaging.api.chat.send import delete_room as _delete_room
from messaging.messaging.api.chat.send import mark_messages_seen as _mark_messages_seen
from messaging.messaging.api.chat.send import mark_room_unread as _mark_room_unread
from messaging.messaging.api.chat.send import send_message as _send_message
from messaging.messaging.api.chat.send import set_room_spam as _set_room_spam
from messaging.messaging.api.chat.send import unarchive_room as _unarchive_room
from messaging.messaging.api.chat.types import (
	CurrentUser,
	MarkSeenResponse,
	MessagesResponse,
	Recipient,
	Room,
	RoomActionResponse,
	RoomFolder,
	RoomsResponse,
	SendMessageResponse,
)


def _require(ptype: str) -> None:
	"""Throw unless the session user may `ptype` every Communication.

	The chat reads and changes the site's Communications with the query builder, which
	applies no permissions, so each endpoint checks the role permission it needs first.
	"""
	if not has_unrestricted_permission(ptype):
		frappe.throw(_("You are not permitted to {0} conversations").format(_(ptype)), frappe.PermissionError)


@frappe.whitelist()
def get_current_user() -> CurrentUser:
	"""
	Get information about the currently logged-in user.

	Returns:
		CurrentUser dict with user details
	"""
	_require("read")
	return _get_current_user()


@frappe.whitelist()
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
	_require("read")
	return _get_rooms(page=page, limit=limit, search=search, medium=medium, folder=folder, unread=unread)


@frappe.whitelist()
def get_room(room_id: str) -> Room:
	"""
	Get the room with one address or number, whether it has messages yet or not.

	Args:
		room_id: The room identifier (format: medium:identifier)

	Returns:
		The Room; one with no messages yet has no last message
	"""
	_require("read")
	return _get_room(room_id=room_id)


@frappe.whitelist()
def search_recipients(txt: str, limit: int = 10) -> list[Recipient]:
	"""
	The addresses and numbers of matching contacts, to start a conversation with.

	Args:
		txt: Part of a name, company, e-mail address or number
		limit: The most contacts to look up

	Returns:
		One Recipient for each address and number of each contact the user may read
	"""
	_require("create")
	return _search_recipients(txt=txt, limit=limit)


@frappe.whitelist()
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
	_require("read")
	return _get_messages(room_id=room_id, page=page, limit=limit, before_id=before_id)


@frappe.whitelist(methods=["POST"])
def send_message(
	room_id: str,
	content: str,
	files: str | list | None = None,
	reply_message_id: str = "",
	subject: str = "",
	client_id: str = "",
) -> SendMessageResponse:
	"""
	Send a new message in a conversation.

	Args:
		room_id: The room identifier
		content: Message content
		files: The files to send, each a dict with the `url` upload_file gave it (JSON string or list)
		reply_message_id: Communication name of message being replied to
		subject: Email subject (optional, auto-generated if empty)
		client_id: The sender's own ID for the message, with which it can be sent again safely
			when the answer got lost

	Returns:
		SendMessageResponse with the created message or error
	"""
	_require("create")
	return _send_message(
		room_id=room_id,
		content=content,
		files=files,
		reply_message_id=reply_message_id,
		subject=subject,
		client_id=client_id,
	)


@frappe.whitelist(methods=["POST"])
def mark_messages_seen(room_id: str) -> MarkSeenResponse:
	"""
	Mark all messages in a room as seen.

	Args:
		room_id: The room identifier

	Returns:
		MarkSeenResponse with success status and count of updated messages
	"""
	# Seeing a message is part of reading it, as when frappe marks one seen for its reader.
	_require("read")
	return _mark_messages_seen(room_id=room_id)


@frappe.whitelist()
def search_rooms(query: str, limit: int = 10) -> list[Room]:
	"""
	Search for rooms matching a query.

	Args:
		query: Search string
		limit: Maximum results to return

	Returns:
		List of matching Room objects
	"""
	_require("read")
	return _get_rooms(page=1, limit=limit, search=query)["rooms"]


@frappe.whitelist()
def get_unread_count() -> int:
	"""
	Get total count of unread messages across all rooms.

	Returns:
		Total unread message count
	"""
	_require("read")
	return _get_unread_count()


@frappe.whitelist()
def get_unread_counts() -> dict[str, int]:
	"""
	Count the unread messages of each medium, archived and spam ones left out.

	Returns:
		The unread messages by communication medium, for the mediums that have any
	"""
	_require("read")
	return _get_unread_counts()


@frappe.whitelist(methods=["POST"])
def archive_room(room_id: str) -> RoomActionResponse:
	"""
	Archive all messages in a room by setting status to 'Closed'.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	_require("write")
	return _archive_room(room_id=room_id)


@frappe.whitelist(methods=["POST"])
def mark_room_unread(room_id: str) -> RoomActionResponse:
	"""
	Mark a room's latest received message as unseen.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	# The reverse of mark_messages_seen, so it needs what that needs.
	_require("read")
	return _mark_room_unread(room_id=room_id)


@frappe.whitelist(methods=["POST"])
def unarchive_room(room_id: str) -> RoomActionResponse:
	"""
	Return an archived room to the inbox.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	_require("write")
	return _unarchive_room(room_id=room_id)


@frappe.whitelist(methods=["POST"])
def mark_room_spam(room_id: str) -> RoomActionResponse:
	"""
	Mark a room's sender as spam, for the messages it has and an email sender's later ones.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	_require("write")
	return _set_room_spam(room_id=room_id, spam=True)


@frappe.whitelist(methods=["POST"])
def unmark_room_spam(room_id: str) -> RoomActionResponse:
	"""
	Take a room's spam mark back and stop marking its sender's later emails.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	_require("write")
	return _set_room_spam(room_id=room_id, spam=False)


@frappe.whitelist(methods=["POST"])
def delete_message(name: str) -> RoomActionResponse:
	"""
	Delete one message of a conversation (moves it to Deleted Documents).

	Args:
		name: The Communication's name

	Returns:
		RoomActionResponse with success status and count of deleted messages
	"""
	_require("delete")
	return _delete_message(name=name)


@frappe.whitelist(methods=["POST"])
def delete_room(room_id: str) -> RoomActionResponse:
	"""
	Delete all messages in a room (moves to trash).

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of deleted messages
	"""
	_require("delete")
	return _delete_room(room_id=room_id)


def _send_push_for_received(
	doc_name: str,
	sender: str,
	phone_no: str,
	content: str,
	medium: str,
	subject: str | None = None,
) -> None:
	"""
	Background job: send push notifications to all users with active subscriptions
	when a new message is received.

	Args:
		doc_name: Communication document name
		sender: Sender identifier (email or phone)
		phone_no: Phone number (for SMS/Phone)
		content: Message content
		medium: Communication medium (Email, SMS, etc.)
		subject: Email subject line
	"""
	# Determine sender display name via Contact lookup
	from messaging.messaging.api.chat.helpers import get_contact_from_identifier
	from messaging.messaging.api.chat.push import send_push_to_user

	identifier = phone_no if medium in ("SMS", "Phone") else sender
	room_id = f"{medium}:{identifier}"

	contact = get_contact_from_identifier(medium, identifier)
	sender_name = (contact.get("full_name") or contact.get("name")) if contact else identifier

	# Truncate body for notification
	body = (content or "").strip()
	# Strip HTML tags for notification body
	body = re.sub(r"<[^>]+>", "", body)
	if len(body) > 200:
		body = body[:200] + "..."

	title = f"{sender_name}"
	if subject and medium == "Email":
		title = f"{sender_name}: {subject}"

	# Get all users with System Manager or any desk access who can read Communication
	# Only send to users who have active push subscriptions (opted-in)
	subscribed_users = frappe.get_all(
		"Push Subscription",
		fields=["user"],
		distinct=True,
	)

	# For the badge on the app's icon, the same for every reader.
	unread = _get_unread_count() if subscribed_users else 0

	for row in subscribed_users:
		user = row["user"]
		# The notification carries the message, so only users who may read it get one.
		if user == "Guest" or not has_unrestricted_permission("read", user=user):
			continue

		try:
			send_push_to_user(
				user=user,
				title=title,
				body=body,
				room_id=room_id,
				communication_name=doc_name,
				unread=unread,
			)
		except Exception as e:
			frappe.log_error(
				f"Push notification failed for user {user}: {e}",
				"Push Notification Error",
			)


def _is_spam(doc: Any) -> bool:
	"""Whether a received Communication is from a sender the chat lists under Spam."""
	if doc.email_status == "Spam":
		return True
	# frappe's Email Rule covers email; a number is spam while one of its messages is marked.
	return doc.communication_medium in ("SMS", "Phone") and bool(
		doc.phone_no
		and frappe.db.exists(
			"Communication",
			{
				"communication_medium": doc.communication_medium,
				"phone_no": doc.phone_no,
				"email_status": "Spam",
			},
		)
	)


def notify_new_communication(doc: Any, method: str | None = None) -> None:
	"""
	Hook function to notify connected clients of new communications.

	Called after a Communication is inserted to trigger realtime updates
	in the chat interface, and send push notifications for received messages.
	(SMS opt-out keywords are handled by the Twilio webhook.)

	Args:
		doc: The Communication document
		method: The hook method name (unused)
	"""
	if doc.communication_type != "Communication":
		return

	# Publish realtime event for chat updates
	frappe.publish_realtime(
		"new_communication",
		{
			"name": doc.name,
			"phone_no": doc.phone_no,
			"sender": doc.sender,
			"recipients": doc.recipients,
			"communication_medium": doc.communication_medium,
			"sent_or_received": doc.sent_or_received,
		},
		# Only sockets that subscribed to Communication, which frappe allows only for users who
		# can read it; the chat view subscribes when it starts listening.
		room=get_doctype_room("Communication"),
		after_commit=True,
	)

	# Send push notifications for received messages, except from a sender marked as spam
	if doc.sent_or_received == "Received" and not _is_spam(doc):
		frappe.enqueue(
			_send_push_for_received,
			queue="short",
			doc_name=doc.name,
			sender=doc.sender,
			phone_no=doc.phone_no,
			content=doc.text_content or doc.content or "",
			medium=doc.communication_medium,
			subject=doc.subject,
			now=getattr(frappe.flags, "in_test", False),
		)
