# Copyright (c) 2025, Avunu LLC
# License: MIT. See license.txt
"""
Message sending functions for the Chat API.

Functions for sending messages and updating message status.
"""

import json
import re
from datetime import datetime
from typing import Any, Literal, cast

import frappe
from frappe import _
from frappe.core.doctype.file.file import File
from frappe.query_builder import DocType, Order
from frappe.utils import get_datetime, now_datetime

from messaging.messaging.api.chat.attachments import (
	attach_files,
	message_files,
	resolve_files,
	signed_link,
	sms_files_error,
)
from messaging.messaging.api.chat.formatting import (
	build_email_html,
	build_quoted_reply,
	html_to_plain_text,
	message_text,
	sms_text,
)
from messaging.messaging.api.chat.helpers import (
	get_room_communications,
	get_user_avatar,
	iso_datetime,
	parse_room_id,
)
from messaging.messaging.api.chat.types import (
	MarkSeenResponse,
	Message,
	RoomActionResponse,
	SendMessageResponse,
)


def get_user_email_signature(user: str) -> str:
	"""
	Get the email signature for a user.

	If the user has an email_signature set, return it.
	Otherwise, generate a default signature using their full name.

	Args:
		user: The user ID (email)

	Returns:
		Plain text email signature
	"""
	if not user:
		return ""

	User = DocType("User")
	result = (
		frappe.qb.from_(User)
		.select(User.email_signature, User.full_name)
		.where(User.name == user)
		.limit(1)
		.run(as_dict=True)
	)

	if not result:
		return ""

	user_doc = result[0]

	# If user has a custom email signature, use it
	email_signature = user_doc.get("email_signature")
	if email_signature:
		# Strip HTML if present
		if "<" in email_signature and ">" in email_signature:
			email_signature = html_to_plain_text(email_signature)
		return email_signature.strip()

	# Otherwise, generate a default signature with their name
	full_name = user_doc.get("full_name") or user
	return f"--\n{full_name}"


def _send_sms(
	content: str,
	identifier: str,
	subject: str,
	ref_dt: str | None,
	ref_name: str | None,
	reply_message_id: str,
	files: list[File],
	client_id: str,
) -> Any:
	"""Send SMS message and return Communication doc."""
	current_user_id = frappe.session.user

	comm_doc = frappe.get_doc(
		{
			"doctype": "Communication",
			"communication_type": "Communication",
			"communication_medium": "SMS",
			"subject": subject,
			"content": content,
			"text_content": content,
			"phone_no": identifier,
			"sender": current_user_id,
			"recipients": identifier,
			"sent_or_received": "Sent",
			"reference_doctype": ref_dt,
			"reference_name": ref_name,
			"in_reply_to": reply_message_id,
			"has_attachment": int(bool(files)),
			"messaging_client_id": client_id or None,
		}
	)
	comm_doc.insert(ignore_permissions=True)
	# The uploads' own records: a copy attach_files makes is not committed when Twilio asks for it.
	media_urls = [signed_link(file) for file in files]
	attach_files(files, str(comm_doc.name))

	try:
		from messaging.messaging.api.twilio_sms import send_sms

		result = send_sms([identifier], content, success_msg=False, media_urls=media_urls)
		if result["success"]:
			comm_doc.db_set("delivery_status", "Sent")
		else:
			err = result["errors"][0] if result["errors"] else {}
			code = err.get("code", "unknown")
			frappe.log_error(f"SMS send failed for {identifier}: Twilio error {code}")
			comm_doc.db_set("delivery_status", "Error")
	except Exception as e:
		frappe.log_error(f"SMS send failed: {e}")
		comm_doc.db_set("delivery_status", "Error")

	return comm_doc


def _send_email(
	content: str,
	identifier: str,
	subject: str,
	ref_dt: str | None,
	ref_name: str | None,
	reply_message_id: str,
	reply_content_for_quote: str | None,
	reply_sender_for_quote: str | None,
	reply_date_for_quote: Any,
	email_signature: str,
	files: list[File],
	client_id: str,
) -> Any:
	"""Send email message and return Communication doc."""
	from frappe.email.doctype.email_account.email_account import EmailAccount
	from frappe.email.email_body import get_message_id

	current_user_id = frappe.session.user

	# Get the default incoming email account for reply-to address
	reply_to_address = None
	default_incoming = EmailAccount.find_default_incoming()
	if default_incoming:
		reply_to_address = default_incoming.email_id

	# Build email content - start with the message
	email_content = content

	# Append email signature if available
	if email_signature:
		email_content = f"{email_content}\n\n{email_signature}"

	# Add quoted reply if this is a reply
	reply: tuple[str, str, str] | None = None
	if reply_content_for_quote and reply_sender_for_quote:
		reply_date_str = ""
		if reply_date_for_quote:
			if isinstance(reply_date_for_quote, datetime):
				reply_date_str = reply_date_for_quote.strftime("%B %d, %Y at %I:%M %p")
			else:
				try:
					dt = get_datetime(reply_date_for_quote) or reply_date_for_quote
					reply_date_str = dt.strftime("%B %d, %Y at %I:%M %p")
				except Exception:
					reply_date_str = str(reply_date_for_quote)

		reply = (reply_content_for_quote, reply_sender_for_quote, reply_date_str)
		# Build quoted reply and append to content (after signature)
		quoted_reply = build_quoted_reply("", reply_content_for_quote, reply_sender_for_quote, reply_date_str)
		# Remove the empty content prefix from build_quoted_reply
		quoted_reply = quoted_reply.lstrip("\n")
		email_content = f"{email_content}\n\n{quoted_reply}"

	new_message_id = get_message_id().strip("<>")
	html_content = build_email_html(content, email_signature, reply)

	comm_doc = frappe.get_doc(
		{
			"doctype": "Communication",
			"communication_type": "Communication",
			"communication_medium": "Email",
			"subject": subject,
			"content": html_content,
			"text_content": email_content,
			"sender": current_user_id,
			"recipients": identifier,
			"sent_or_received": "Sent",
			"reference_doctype": ref_dt,
			"reference_name": ref_name,
			"message_id": new_message_id,
			"in_reply_to": reply_message_id,
			"status": "Linked",
			"has_attachment": int(bool(files)),
			"messaging_client_id": client_id or None,
		}
	)
	comm_doc.insert(ignore_permissions=True)
	comm_name = str(comm_doc.name)
	attachments = [{"fid": name} for name in attach_files(files, comm_name)]

	try:
		frappe.sendmail(
			recipients=[identifier],
			sender=str(current_user_id),
			subject=subject,
			message=html_content,
			reference_doctype=ref_dt,
			reference_name=ref_name,
			message_id=new_message_id,
			in_reply_to=reply_message_id,
			communication=comm_name,
			reply_to=reply_to_address,
			attachments=attachments,
			delayed=True,
		)
	except Exception as e:
		frappe.log_error(f"Email send failed: {e}")
		frappe.db.set_value("Communication", comm_name, "delivery_status", "Error")

	return comm_doc


def _base_subject(subject: str) -> str:
	"""A subject without its reply and forward prefixes, to tell whether two are of one thread."""
	return re.sub(r"^(\s*(re|fwd?)\s*:)+", "", subject, flags=re.IGNORECASE).strip().lower()


def _sent_message(comm: Any) -> Message:
	"""A Communication the user sent, as the conversation shows it."""
	user = str(comm.owner)
	sent_at = get_datetime(comm.communication_date) or now_datetime()
	return {
		"_id": str(comm.name),
		"senderId": user,
		"content": message_text(comm.text_content, comm.content, comm.subject, comm.communication_medium),
		"username": str(frappe.get_value("User", user, "full_name") or user),
		"avatar": get_user_avatar(user),
		"date": sent_at.strftime("%d %b %Y"),
		"timestamp": sent_at.strftime("%-I:%M %p"),
		"createdAt": iso_datetime(sent_at),
		"system": False,
		"saved": True,
		"distributed": False,
		"seen": False,
		"deleted": False,
		"edited": False,
		"failure": False,
		"disableActions": False,
		"disableReactions": True,
		"files": message_files(str(comm.name)) if comm.has_attachment else [],
		"communicationName": str(comm.name),
		"communicationMedium": cast(
			Literal["Email", "SMS", "Phone", "Chat", "Other"], comm.communication_medium or "Email"
		),
		"sentOrReceived": "Sent",
		"subject": comm.subject,
		"referenceDoctype": comm.reference_doctype,
		"referenceName": comm.reference_name,
	}


def _sent_as(client_id: str) -> Message | None:
	"""The message the user already sent with a client's own ID for it, if there is one."""
	name = frappe.db.get_value(
		"Communication", {"messaging_client_id": client_id, "owner": frappe.session.user}, "name"
	)
	return _sent_message(frappe.get_doc("Communication", str(name))) if name else None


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

	Creates a Communication document and sends via the appropriate medium.

	Args:
		room_id: The room identifier
		content: Message content
		files: The files to send, each a dict with the `url` upload_file gave it (JSON string or list)
		reply_message_id: Communication name of message being replied to
		subject: Email subject (optional, auto-generated if empty). One that is not the thread's
			own sends the e-mail as a new thread, unless it answers a given message
		client_id: The sender's own ID for the message. Sending it again sends nothing and returns
			the message it was sent as

	Returns:
		SendMessageResponse with the created message or error
	"""
	current_user_id = frappe.session.user

	if client_id and (sent := _sent_as(client_id)):
		return {"success": True, "message": sent, "error": None}

	# Parse files
	if isinstance(files, str):
		try:
			files = json.loads(files) if files else []
		except json.JSONDecodeError:
			files = []

	room_parts = parse_room_id(room_id)
	medium = room_parts.get("medium")
	identifier = room_parts.get("identifier")
	ref_dt = room_parts.get("reference_doctype")
	ref_name = room_parts.get("reference_name")

	if not medium or not identifier:
		return {"success": False, "message": None, "error": _("Invalid room ID")}

	if medium == "Phone":
		return {"success": False, "message": None, "error": _("A phone call cannot be answered here")}

	try:
		attached = resolve_files(files if isinstance(files, list) else [])
	except frappe.PermissionError as e:
		return {"success": False, "message": None, "error": str(e)}
	if medium == "SMS" and (error := sms_files_error(attached)):
		return {"success": False, "message": None, "error": error}

	try:
		Communication = DocType("Communication")

		# Variables for reply handling
		original_subject: str | None = None
		reply_content_for_quote: str | None = None
		reply_sender_for_quote: str | None = None
		reply_date_for_quote: Any = None
		latest_received_name: str | None = None

		# Get reply context
		is_reply = bool(reply_message_id)
		if reply_message_id:
			reply_comm = (
				frappe.qb.from_(Communication)
				.select(
					Communication.name,
					Communication.message_id,
					Communication.subject,
					Communication.sent_or_received,
					Communication.content,
					Communication.text_content,
					Communication.sender,
					Communication.sender_full_name,
					Communication.communication_date,
				)
				.where(Communication.name == reply_message_id)
				.limit(1)
				.run(as_dict=True)
			)
			if reply_comm:
				original_subject = reply_comm[0].get("subject")
				reply_content_for_quote = reply_comm[0].get("text_content") or reply_comm[0].get("content")
				reply_sender_for_quote = reply_comm[0].get("sender_full_name") or reply_comm[0].get("sender")
				reply_date_for_quote = reply_comm[0].get("communication_date")
				if reply_comm[0].get("sent_or_received") == "Received":
					latest_received_name = reply_comm[0].get("name")
		else:
			# Find latest message in thread
			latest_in_thread = (
				frappe.qb.from_(Communication)
				.select(
					Communication.name,
					Communication.message_id,
					Communication.subject,
					Communication.sent_or_received,
					Communication.content,
					Communication.text_content,
					Communication.sender,
					Communication.sender_full_name,
					Communication.communication_date,
				)
				.where(Communication.communication_type == "Communication")
				.where(Communication.communication_medium == medium)
			)

			if medium in ("SMS", "Phone"):
				latest_in_thread = latest_in_thread.where(Communication.phone_no == identifier)
			else:
				latest_in_thread = latest_in_thread.where(
					(Communication.sender == identifier) | (Communication.recipients.like(f"%{identifier}%"))
				)

			if ref_dt and ref_name:
				latest_in_thread = latest_in_thread.where(Communication.reference_doctype == ref_dt)
				latest_in_thread = latest_in_thread.where(Communication.reference_name == ref_name)

			latest_in_thread = (
				latest_in_thread.orderby(Communication.communication_date, order=Order.desc)
				.limit(1)
				.run(as_dict=True)
			)

			if latest_in_thread:
				reply_message_id = latest_in_thread[0].get("name")
				original_subject = latest_in_thread[0].get("subject")
				reply_content_for_quote = latest_in_thread[0].get("text_content") or latest_in_thread[0].get(
					"content"
				)
				reply_sender_for_quote = latest_in_thread[0].get("sender_full_name") or latest_in_thread[
					0
				].get("sender")
				reply_date_for_quote = latest_in_thread[0].get("communication_date")
				if latest_in_thread[0].get("sent_or_received") == "Received":
					latest_received_name = latest_in_thread[0].get("name")

		# A new subject starts a new e-mail thread: nothing to quote or to answer.
		new_thread = (
			medium == "Email"
			and not is_reply
			and bool(subject and original_subject)
			and _base_subject(subject) != _base_subject(original_subject or "")
		)
		if new_thread:
			reply_message_id = ""
			reply_content_for_quote = None
			latest_received_name = None

		# Auto-generate subject
		if not subject:
			if medium == "Email":
				if original_subject:
					if original_subject.lower().startswith("re:"):
						subject = original_subject
					else:
						subject = f"Re: {original_subject}"
				else:
					subject = f"Message to {identifier}"
			else:
				subject = f"Message to {identifier}"

		# Create and send based on medium
		if medium == "SMS":
			comm_doc = _send_sms(
				sms_text(content),
				identifier,
				subject,
				ref_dt,
				ref_name,
				reply_message_id,
				attached,
				client_id,
			)
		else:
			# Get user's email signature
			email_signature = get_user_email_signature(str(current_user_id))

			comm_doc = _send_email(
				content,
				identifier,
				subject,
				ref_dt,
				ref_name,
				reply_message_id,
				reply_content_for_quote,
				reply_sender_for_quote,
				reply_date_for_quote,
				email_signature,
				attached,
				client_id,
			)

		# Update original message status
		if latest_received_name:
			frappe.db.set_value("Communication", latest_received_name, "status", "Replied")

		return {
			"success": True,
			"message": _sent_message(comm_doc),
			"error": None,
		}

	except frappe.UniqueValidationError:
		# The same message was being sent at the same time, and that one is stored now. This
		# transaction began before it was, so it has to end to see it.
		frappe.db.rollback()
		sent = _sent_as(client_id) if client_id else None
		if not sent:
			raise
		frappe.clear_messages()
		return {"success": True, "message": sent, "error": None}

	except Exception as e:
		frappe.log_error(f"Send message failed: {e}")
		return {"success": False, "message": None, "error": str(e)}


def mark_messages_seen(room_id: str) -> MarkSeenResponse:
	"""
	Mark all messages in a room as seen.

	Args:
		room_id: The room identifier

	Returns:
		MarkSeenResponse with success status and count of updated messages
	"""
	room_parts = parse_room_id(room_id)
	medium = room_parts.get("medium")
	identifier = room_parts.get("identifier")
	ref_dt = room_parts.get("reference_doctype")
	ref_name = room_parts.get("reference_name")

	if not medium or not identifier:
		return {"success": False, "count": 0}

	Communication = DocType("Communication")

	query = (
		frappe.qb.from_(Communication)
		.select(Communication.name)
		.where(Communication.communication_type == "Communication")
		.where(Communication.communication_medium == medium)
		.where(Communication.sent_or_received == "Received")
		.where(Communication.seen == 0)
	)

	if medium in ("SMS", "Phone"):
		query = query.where(Communication.phone_no == identifier)
	else:
		query = query.where(Communication.sender == identifier)

	if ref_dt and ref_name:
		query = query.where(Communication.reference_doctype == ref_dt)
		query = query.where(Communication.reference_name == ref_name)

	unseen = query.run(as_dict=True)

	count = 0
	for comm in unseen:
		frappe.db.set_value("Communication", comm["name"], "seen", 1)
		count += 1

	return {"success": True, "count": count}


def _invalid_room() -> RoomActionResponse:
	"""The response to an action on a room ID with no medium or identifier."""
	return {"success": False, "count": 0, "error": _("Invalid room ID")}


def _is_room_id(room_id: str) -> bool:
	"""Whether a room ID names a medium and an identifier."""
	room = parse_room_id(room_id)
	return bool(room["medium"] and room["identifier"])


def mark_room_unread(room_id: str) -> RoomActionResponse:
	"""
	Mark a room's latest received message as unseen, so the room shows as unread again.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse; its count is 0 when the room has no received message
	"""
	if not _is_room_id(room_id):
		return _invalid_room()

	comms = get_room_communications(room_id)
	received = [c for c in comms if c["sent_or_received"] == "Received"]
	if not received:
		return {"success": False, "count": 0, "error": _("This conversation has no received messages")}

	values: dict[str, Any] = {"seen": 0}
	if received[0]["status"] == "Closed" and comms[0]["status"] != "Closed":
		# A message sent since took the conversation back to the inbox, where an archived message
		# does not count as unread. That message answered this one.
		values["status"] = "Replied"
	frappe.db.set_value("Communication", received[0]["name"], values)
	return {"success": True, "count": 1, "error": None}


def archive_room(room_id: str) -> RoomActionResponse:
	"""
	Archive all messages in a room by setting status to 'Closed'.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	if not _is_room_id(room_id):
		return _invalid_room()

	comms = get_room_communications(room_id)
	for comm in comms:
		frappe.db.set_value("Communication", comm["name"], "status", "Closed")

	return {"success": True, "count": len(comms), "error": None}


def unarchive_room(room_id: str) -> RoomActionResponse:
	"""
	Return an archived room to the inbox.

	Archiving replaces each message's status, so this works out the one it had: a received
	message with a later sent one was replied to, any other received one is open, and a sent
	one is linked, as send_message leaves it.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	if not _is_room_id(room_id):
		return _invalid_room()

	count = 0
	answered = False
	for comm in get_room_communications(room_id):
		sent = comm["sent_or_received"] == "Sent"
		if comm["status"] == "Closed":
			status = "Linked" if sent else "Replied" if answered else "Open"
			frappe.db.set_value("Communication", comm["name"], "status", status)
			count += 1
		answered = answered or sent

	return {"success": True, "count": count, "error": None}


def set_room_spam(room_id: str, spam: bool) -> RoomActionResponse:
	"""
	Mark a room's sender as spam, or take the mark back.

	Uses the two records frappe's own email inbox does: each received message's email_status,
	and for an email address an Email Rule, with which frappe marks that sender's later emails.
	A number has no such rule; its room stays spam while one of its messages is marked.

	Args:
		room_id: The room identifier
		spam: Whether the sender is spam

	Returns:
		RoomActionResponse with success status and count of updated messages
	"""
	if not _is_room_id(room_id):
		return _invalid_room()

	room = parse_room_id(room_id)
	received = [c for c in get_room_communications(room_id) if c["sent_or_received"] == "Received"]
	if not received:
		return {"success": False, "count": 0, "error": _("This conversation has no received messages")}

	for comm in received:
		frappe.db.set_value("Communication", comm["name"], "email_status", "Spam" if spam else "Open")

	if room["medium"] not in ("SMS", "Phone"):
		rule = frappe.db.get_value("Email Rule", {"email_id": room["identifier"]})
		if rule:
			frappe.db.set_value("Email Rule", rule, "is_spam", int(spam))
		elif spam:
			frappe.get_doc({"doctype": "Email Rule", "email_id": room["identifier"], "is_spam": 1}).insert(
				ignore_permissions=True
			)

	return {"success": True, "count": len(received), "error": None}


def delete_message(name: str) -> RoomActionResponse:
	"""
	Delete one message of a conversation (moves it to Deleted Documents).

	Args:
		name: The Communication's name

	Returns:
		RoomActionResponse with success status and count of deleted messages
	"""
	# A Communication is also how frappe keeps automated messages, which the chat never lists.
	if frappe.db.get_value("Communication", name, "communication_type") != "Communication":
		return {"success": False, "count": 0, "error": _("Message not found")}

	frappe.delete_doc("Communication", name, force=True)
	return {"success": True, "count": 1, "error": None}


def delete_room(room_id: str) -> RoomActionResponse:
	"""
	Delete all messages in a room.

	Args:
		room_id: The room identifier

	Returns:
		RoomActionResponse with success status and count of deleted messages
	"""
	if not _is_room_id(room_id):
		return _invalid_room()

	count = 0
	errors = []
	for comm in get_room_communications(room_id):
		try:
			frappe.delete_doc("Communication", comm["name"], force=True)
			count += 1
		except Exception as e:
			errors.append(f"{comm['name']}: {e!s}")

	error_msg = "; ".join(errors) if errors else None
	return {"success": len(errors) == 0, "count": count, "error": error_msg}
