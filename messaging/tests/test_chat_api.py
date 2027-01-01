# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""The chat endpoints: what each returns, what each changes, and who may call it."""

import json
from datetime import datetime
from typing import Any, cast
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qsl

import frappe
from frappe.core.doctype.communication.communication import Communication
from frappe.core.doctype.file.file import File
from frappe.realtime import get_doctype_room
from frappe.tests.classes import IntegrationTestCase
from werkzeug.test import EnvironBuilder

from messaging.messaging.api.chat import api, attachments, send
from messaging.tests.utils import (
	as_user,
	make_communication,
	make_contact,
	make_user,
	messaging_settings,
	unique_phone,
)

TWILIO_SEND = "messaging.messaging.api.twilio_sms.send_sms"


class ChatTestCase(IntegrationTestCase):
	def setUp(self) -> None:
		frappe.set_user("Administrator")
		self.phone = unique_phone()
		self.room = f"SMS:{self.phone}"

	def tearDown(self) -> None:
		frappe.set_user("Administrator")
		frappe.db.rollback()


class TestReads(ChatTestCase):
	def test_get_current_user_describes_the_session_user(self) -> None:
		user = api.get_current_user()
		self.assertEqual(user["_id"], "Administrator")
		self.assertIn("state", user["status"])
		self.assertTrue(user["avatar"])

	def test_get_rooms_groups_a_conversation_into_one_room(self) -> None:
		contact = make_contact(phone=self.phone)
		make_communication(phone_no=self.phone, content="first")
		make_communication(phone_no=self.phone, content="second")

		rooms = api.get_rooms(search=self.phone)["rooms"]

		room = next(r for r in rooms if r["roomId"] == self.room)
		self.assertEqual(room["unreadCount"], 2)
		self.assertEqual(room["contactName"], contact.name)
		self.assertTrue(room["hasUnreplied"])
		self.assertEqual(room["lastMessage"]["content"], "second")

	def test_get_rooms_filters_by_medium_and_pages(self) -> None:
		make_communication(phone_no=self.phone)
		email = f"{frappe.generate_hash(length=8)}@example.com"
		make_communication(medium="Email", sender=email, subject="Quote request")

		sms = api.get_rooms(medium="SMS", search=self.phone)
		self.assertTrue(all(r["communicationMedium"] == "SMS" for r in sms["rooms"]))
		mail = api.get_rooms(medium="Email", search=email)
		self.assertEqual([r["roomId"] for r in mail["rooms"]], [f"Email:{email}"])
		self.assertEqual(mail["rooms"][0]["lastMessage"]["content"], "Quote request")

		first = api.get_rooms(page=1, limit=1)
		self.assertEqual(len(first["rooms"]), 1)
		self.assertTrue(first["hasMore"])

	def test_get_rooms_finds_a_room_by_its_contacts_name(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		contact = make_contact(email=email, first_name="Zebedee", last_name=frappe.generate_hash(length=6))
		make_communication(medium="Email", sender=email)

		rooms = api.get_rooms(search=f"Zebedee {contact.last_name}")["rooms"]

		self.assertIn(f"Email:{email}", [r["roomId"] for r in rooms])

	def test_search_rooms_returns_the_matching_rooms(self) -> None:
		make_communication(phone_no=self.phone)
		self.assertIn(self.room, [r["roomId"] for r in api.search_rooms(query=self.phone)])

	def test_get_messages_lists_the_room_oldest_first(self) -> None:
		first = make_communication(phone_no=self.phone, content="one")
		reply = make_communication(
			sent_or_received="Sent", phone_no=self.phone, content="two", in_reply_to=first.name
		)
		frappe.db.set_value("Communication", reply.name, "delivery_status", "Sent")

		result = api.get_messages(room_id=self.room)

		self.assertEqual([m["content"] for m in result["messages"]], ["one", "two"])
		self.assertEqual(result["total"], 2)
		sent = result["messages"][1]
		self.assertEqual(sent["sentOrReceived"], "Sent")
		self.assertTrue(sent["distributed"])

	def test_get_messages_pages_from_the_newest(self) -> None:
		for n in range(3):
			make_communication(phone_no=self.phone, content=f"m{n}")
		page = api.get_messages(room_id=self.room, page=1, limit=2)
		self.assertEqual([m["content"] for m in page["messages"]], ["m1", "m2"])
		self.assertTrue(page["hasMore"])
		older = api.get_messages(room_id=self.room, page=2, limit=2)
		self.assertEqual([m["content"] for m in older["messages"]], ["m0"])

	def test_get_messages_shows_an_emails_subject_attachment_and_reply(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		first = make_communication(medium="Email", sender=email, subject="Invoice", content="<p>Hi</p>")
		second = make_communication(
			medium="Email",
			sender=email,
			subject="Re: Invoice",
			content="Thanks\n\nOn Mon, Jan 5, 2026 at 9:00 AM Someone wrote:\n> Hi",
			in_reply_to=first.name,
		)
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "quote.txt",
				"attached_to_doctype": "Communication",
				"attached_to_name": second.name,
				"content": b"the quote",
				"is_private": 1,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Communication", second.name, "has_attachment", 1)

		messages = api.get_messages(room_id=f"Email:{email}")["messages"]

		latest = messages[-1]
		self.assertTrue(latest["content"].startswith("**Re: Invoice**"))
		self.assertNotIn("wrote:", latest["content"])
		self.assertEqual(latest["files"][0]["extension"], "txt")
		self.assertEqual(latest["replyMessage"]["_id"], first.name)
		self.assertEqual(latest["replyMessage"]["content"], "Hi")

	def test_dates_carry_the_sites_utc_offset(self) -> None:
		make_communication(phone_no=self.phone)
		last = api.get_rooms(search=self.phone)["rooms"][0]["lastMessage"]
		message = api.get_messages(room_id=self.room)["messages"][0]
		self.assertEqual(last["createdAt"], message["createdAt"])
		self.assertIsNotNone(datetime.fromisoformat(message["createdAt"]).utcoffset())

	def test_get_messages_leaves_out_an_address_that_contains_this_one(self) -> None:
		name = frappe.generate_hash(length=8)
		mine = make_communication(medium="Email", sent_or_received="Sent", recipients=f"{name}@example.com")
		make_communication(medium="Email", sent_or_received="Sent", recipients=f"jim{name}@example.com")

		messages = api.get_messages(room_id=f"Email:{name}@example.com")

		self.assertEqual([m["_id"] for m in messages["messages"]], [mine.name])
		self.assertEqual(messages["total"], 1)

	def test_get_messages_of_an_invalid_room_is_empty(self) -> None:
		self.assertEqual(api.get_messages(room_id="")["messages"], [])

	def test_get_unread_count_counts_unseen_received_messages(self) -> None:
		before = api.get_unread_count()
		make_communication(phone_no=self.phone)
		make_communication(sent_or_received="Sent", phone_no=self.phone)
		self.assertEqual(api.get_unread_count(), before + 1)

	def test_unread_counts_are_by_medium_and_leave_out_archived_rooms(self) -> None:
		before = api.get_unread_counts()
		make_communication(phone_no=self.phone)
		make_communication(medium="Email", sender="new@example.com")
		counts = api.get_unread_counts()
		for medium in ("SMS", "Email"):
			self.assertEqual(counts[medium], before.get(medium, 0) + 1)

		api.archive_room(room_id=self.room)
		self.assertEqual(api.get_unread_counts().get("SMS", 0), before.get("SMS", 0))

	def test_get_rooms_lists_only_unread_rooms_when_asked(self) -> None:
		make_communication(phone_no=self.phone)
		self.assertEqual(len(api.get_rooms(search=self.phone, unread=True)["rooms"]), 1)
		api.mark_messages_seen(room_id=self.room)
		self.assertEqual(api.get_rooms(search=self.phone, unread=True)["rooms"], [])
		for off in (0, "0"):
			with self.subTest(off=off):
				self.assertEqual(len(api.get_rooms(search=self.phone, unread=cast(Any, off))["rooms"]), 1)

	def test_a_room_counts_its_unread_messages_as_the_channels_do(self) -> None:
		def unread() -> int:
			return api.get_rooms(search=self.phone)["rooms"][0]["unreadCount"]

		before = api.get_unread_counts().get("SMS", 0)
		make_communication(phone_no=self.phone, communication_date="2026-01-01 09:00:00")
		api.archive_room(room_id=self.room)
		self.assertEqual(unread(), 1)

		# What was archived no longer counts once the conversation is back in the inbox.
		make_communication(phone_no=self.phone, communication_date="2026-01-02 09:00:00")
		self.assertEqual(unread(), 1)
		self.assertEqual(api.get_unread_counts()["SMS"], before + 1)

		# Unless it is marked as unread there.
		api.archive_room(room_id=self.room)
		make_communication(
			phone_no=self.phone, sent_or_received="Sent", communication_date="2026-01-03 09:00:00"
		)
		self.assertEqual(unread(), 0)
		api.mark_room_unread(room_id=self.room)
		self.assertEqual(unread(), 1)
		self.assertEqual(api.get_unread_counts()["SMS"], before + 1)


class TestNewConversations(ChatTestCase):
	"""A conversation is opened by its address or number, whether it has messages or not."""

	def test_an_address_nobody_wrote_to_opens_an_empty_room(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		before = frappe.db.count("Communication")
		room = api.get_room(room_id=f"Email:{email}")
		self.assertEqual((room["roomId"], room["emailId"]), (f"Email:{email}", email))
		self.assertNotIn("lastMessage", room)
		self.assertEqual(frappe.db.count("Communication"), before)

	def test_an_existing_room_is_found_in_any_folder_and_form(self) -> None:
		make_communication(phone_no=self.phone, content="hello")
		api.archive_room(room_id=self.room)
		frappe.db.set_single_value("System Settings", "country", "United States")
		typed = f"({self.phone[2:5]}) {self.phone[5:8]}-{self.phone[8:]}"
		for number in (self.phone, typed):
			with self.subTest(number):
				room = api.get_room(room_id=f"SMS:{number}")
				self.assertEqual(room["roomId"], self.room)
				self.assertEqual(room["lastMessage"]["content"], "hello")

		name = frappe.generate_hash(length=8)
		kept = f"Dana <{name}@example.com>"
		comm = make_communication(medium="Email", sent_or_received="Sent", recipients=f"{name}@example.com")
		# Saving takes `<name@...>` for a tag when the name starts with a letter.
		comm.db_set("recipients", kept)
		make_communication(medium="Email", sent_or_received="Sent", recipients=f"x{name}@example.com")
		self.assertEqual(api.get_room(room_id=f"Email:{name.upper()}@example.com")["roomId"], f"Email:{kept}")

	def test_what_is_no_address_or_number_is_refused(self) -> None:
		for room_id in (
			"Email:nobody",
			"Email:a@example.com, b@example.com",
			"SMS:12",
			"Email:",
			"Fax:1",
			"",
		):
			with self.subTest(room_id), self.assertRaises(frappe.ValidationError):
				api.get_room(room_id=room_id)

	def test_a_refused_room_id_is_shown_as_text(self) -> None:
		for medium in ("Email", "SMS"):
			with self.subTest(medium), self.assertRaises(frappe.ValidationError) as refused:
				api.get_room(room_id=f"{medium}:<img src=x onerror=alert(1)>")
			self.assertNotIn("<img", str(refused.exception))
			self.assertIn("&lt;img", str(refused.exception))

	def test_search_recipients_offers_each_address_and_number(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		contact = make_contact(phone=self.phone, email=email)
		expected = [
			{"roomId": f"Email:{email}", "medium": "Email", "address": email, "name": contact.full_name},
			{"roomId": self.room, "medium": "SMS", "address": self.phone, "name": contact.full_name},
		]
		typed = f"{self.phone[2:5]}-{self.phone[5:8]}-{self.phone[8:]}"
		for txt in (contact.first_name, email, typed):
			with self.subTest(txt):
				self.assertEqual(api.search_recipients(txt=str(txt)), expected)
		self.assertEqual(api.search_recipients(txt=" "), [])

	def test_search_recipients_shows_only_contacts_the_user_may_read(self) -> None:
		contact = make_contact(phone=self.phone)
		with (
			as_user(make_user(roles=("Inbox User",))),
			patch("messaging.messaging.api.chat.retrieve.frappe.has_permission", return_value=False),
		):
			self.assertEqual(api.search_recipients(txt=str(contact.first_name)), [])

	def test_a_subject_of_its_own_starts_a_new_email_thread(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		first = make_communication(medium="Email", sender=email, subject="Booking", content="Old words")
		cases = (
			("RE: booking", "", first.name),
			("Parking", "", ""),
			("Parking", first.name, first.name),
		)
		for subject, reply_to, answers in cases:
			with self.subTest(subject, reply_to=reply_to), patch("frappe.sendmail") as sendmail:
				frappe.db.delete("Communication", {"recipients": email, "sent_or_received": "Sent"})
				first.db_set("status", "Open")
				api.send_message(
					room_id=f"Email:{email}", content="Hi", subject=subject, reply_message_id=reply_to
				)
				kwargs = sendmail.call_args.kwargs
				self.assertEqual((kwargs["subject"], kwargs["in_reply_to"]), (subject, answers))
				self.assertEqual("Old words" in kwargs["message"], bool(answers))
				# Only what is answered counts as such.
				status = frappe.db.get_value("Communication", first.name, "status")
				self.assertEqual(status, "Replied" if answers else "Open")

	def test_a_phone_call_is_not_answered_by_email(self) -> None:
		make_communication(medium="Phone", phone_no=self.phone)
		with patch("frappe.sendmail") as sendmail:
			self.assertFalse(api.send_message(room_id=f"Phone:{self.phone}", content="Hi")["success"])
		sendmail.assert_not_called()


class TestChanges(ChatTestCase):
	def test_send_message_by_sms_records_and_sends_it(self) -> None:
		received = make_communication(phone_no=self.phone, subject="Question")
		with patch(TWILIO_SEND, return_value={"success": [self.phone], "errors": []}) as send:
			result = api.send_message(room_id=self.room, content="On our way")

		self.assertTrue(result["success"], result["error"])
		message = result["message"]
		assert message is not None
		send.assert_called_once_with([self.phone], "On our way", success_msg=False, media_urls=[])
		comm = cast(Communication, frappe.get_doc("Communication", message["_id"]))
		self.assertEqual((comm.communication_medium, comm.sent_or_received), ("SMS", "Sent"))
		self.assertEqual(comm.delivery_status, "Sent")
		self.assertEqual(comm.in_reply_to, received.name)
		self.assertEqual(frappe.db.get_value("Communication", received.name, "status"), "Replied")

	def test_send_message_sends_the_reply_box_html_as_plain_text_sms(self) -> None:
		with patch(TWILIO_SEND, return_value={"success": [self.phone], "errors": []}) as send:
			result = api.send_message(room_id=self.room, content="<p>On our way &amp; parking</p><p></p>")
		# The chat shows the message as text too.
		self.assertEqual(result["message"]["content"], "On our way & parking")

		self.assertTrue(result["success"], result["error"])
		send.assert_called_once_with([self.phone], "On our way & parking", success_msg=False, media_urls=[])

	def test_send_message_records_an_sms_twilio_refused(self) -> None:
		failed = {"success": [], "errors": [{"status": "error", "number": self.phone, "code": 21610}]}
		with patch(TWILIO_SEND, return_value=failed):
			result = api.send_message(room_id=self.room, content="Hello")
		message = result["message"]
		assert message is not None
		self.assertEqual(frappe.db.get_value("Communication", message["_id"], "delivery_status"), "Error")

	def test_send_message_records_an_sms_that_raised(self) -> None:
		with patch(TWILIO_SEND, side_effect=RuntimeError("gateway down")):
			result = api.send_message(room_id=self.room, content="Hello")
		message = result["message"]
		assert message is not None
		self.assertEqual(frappe.db.get_value("Communication", message["_id"], "delivery_status"), "Error")

	def test_send_message_by_email_quotes_the_thread_and_signs_it(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		make_communication(
			medium="Email",
			sender=email,
			subject="Booking",
			content="Can we move it?",
			recipients="us@example.com",
		)
		user = make_user(roles=("System Manager",))
		frappe.db.set_value("User", user, "email_signature", "<p>Jo Bloggs<br>Avunu</p>")

		with as_user(user), patch("frappe.sendmail") as sendmail:
			result = api.send_message(
				room_id=f"Email:{email}", content="Yes, Tuesday works.", files=json.dumps([])
			)

		self.assertTrue(result["success"], result["error"])
		message = result["message"]
		assert message is not None
		self.assertEqual(message["subject"], "Re: Booking")
		kwargs = sendmail.call_args.kwargs
		self.assertEqual(kwargs["recipients"], [email])
		comm = cast(Communication, frappe.get_doc("Communication", message["_id"]))
		self.assertIn("Jo Bloggs", comm.text_content or "")
		self.assertIn("> Can we move it?", comm.text_content or "")
		# Gmail folds away only what is marked up as its own quotes are.
		quote = kwargs["message"].split('<div class="gmail_quote')[1]
		self.assertRegex(quote, r'(?s)wrote:.*<blockquote class="gmail_quote".*Can we move it\?')
		self.assertNotIn("&gt; Can we", quote)
		# The reply box shows the message as the thread will when it is read again.
		stored = api.get_messages(f"Email:{email}")["messages"][-1]
		self.assertEqual((stored["_id"], stored["content"]), (message["_id"], message["content"]))
		self.assertTrue(message["content"].startswith("**Re: Booking**"))

		# An answer to that e-mail shows what it said, without what it quoted itself.
		make_communication(
			medium="Email",
			sender=email,
			subject="Re: Booking",
			content="Great.",
			recipients="us@example.com",
			in_reply_to=comm.name,
		)
		answered = api.get_messages(room_id=f"Email:{email}")["messages"][-1].get("replyMessage")
		assert answered is not None
		self.assertIn("Yes, Tuesday works.", answered["content"])
		self.assertNotIn("Can we move it?", answered["content"])

	def test_a_message_sent_again_with_its_id_goes_out_once(self) -> None:
		client_id = frappe.generate_hash(length=20)
		with patch(TWILIO_SEND, return_value={"success": True, "errors": []}) as send_sms:
			first = api.send_message(room_id=self.room, content="<p>On my way</p>", client_id=client_id)
			again = api.send_message(room_id=self.room, content="<p>On my way</p>", client_id=client_id)
			other = api.send_message(room_id=self.room, content="<p>On my way</p>")
		assert first["message"] and again["message"] and other["message"]
		self.assertEqual(again["message"], first["message"])
		self.assertNotEqual(other["message"]["_id"], first["message"]["_id"])
		self.assertEqual(send_sms.call_count, 2)

		# The ID is the sender's own: it does not show another user's message.
		with as_user(make_user(roles=("System Manager",))):
			self.assertIsNone(send._sent_as(client_id))

	def test_two_sends_of_one_message_at_once_store_one(self) -> None:
		client_id = frappe.generate_hash(length=20)
		with patch(TWILIO_SEND, return_value={"success": True, "errors": []}) as send_sms:
			first = api.send_message(room_id=self.room, content="Hi", client_id=client_id)["message"]
			# The second one looked before the first was stored.
			with patch.object(send, "_sent_as", side_effect=[None, first]), patch("frappe.db.rollback"):
				result = api.send_message(room_id=self.room, content="Hi", client_id=client_id)
		self.assertEqual(result, {"success": True, "message": first, "error": None})
		send_sms.assert_called_once()

	def upload(self, name: str = "map.txt", **fields: Any) -> File:
		"""A file as the reply box uploads it: private, and attached to nothing yet."""
		doc = {"doctype": "File", "file_name": name, "content": b"turn left", "is_private": 1, **fields}
		return cast(File, frappe.get_doc(doc).insert(ignore_permissions=True))

	def test_an_email_carries_the_files_it_was_given(self) -> None:
		uploaded = self.upload()
		with patch("frappe.sendmail") as sendmail:
			result = api.send_message(
				room_id="Email:jo@example.com",
				content="",
				files=json.dumps([{"name": "map.txt", "url": uploaded.file_url}]),
				subject="Directions",
			)
		message = result["message"]
		assert message is not None
		self.assertEqual(message["subject"], "Directions")
		self.assertEqual([file["name"] for file in message["files"]], [uploaded.file_name])
		self.assertTrue(message["files"][0]["url"].endswith(str(uploaded.file_url)))
		# The upload itself becomes the message's attachment, and is what the mail carries.
		uploaded.reload()
		self.assertEqual(
			(uploaded.attached_to_doctype, uploaded.attached_to_name), ("Communication", message["_id"])
		)
		self.assertEqual(sendmail.call_args.kwargs["attachments"], [{"fid": uploaded.name}])
		# And the conversation shows it when it is loaded again.
		(shown,) = api.get_messages(room_id="Email:jo@example.com")["messages"]
		self.assertEqual(shown["files"], message["files"])

	def test_a_file_of_another_document_is_attached_as_a_copy(self) -> None:
		contact = make_contact()
		file = self.upload(attached_to_doctype="Contact", attached_to_name=contact.name)
		with patch("frappe.sendmail"):
			result = api.send_message(
				room_id="Email:jo@example.com", content="Here", files=[{"url": file.file_url}]
			)
		message = result["message"]
		assert message is not None
		file.reload()
		self.assertEqual(file.attached_to_name, contact.name)
		self.assertTrue(
			frappe.db.exists("File", {"attached_to_name": message["_id"], "file_url": file.file_url})
		)

	def test_a_file_the_user_may_not_read_is_not_sent(self) -> None:
		secret = self.upload(content=frappe.generate_hash().encode())
		before = frappe.db.count("Communication")
		with as_user(make_user(roles=("Inbox User",))), patch("frappe.sendmail") as sendmail:
			for url in (secret.file_url, "/private/files/none.txt", None):
				with self.subTest(url=url):
					result = api.send_message(
						room_id="Email:jo@example.com", content="Here", files=[{"url": url}]
					)
					self.assertFalse(result["success"])
		sendmail.assert_not_called()
		self.assertEqual(frappe.db.count("Communication"), before)

	def test_a_text_message_links_to_its_files(self) -> None:
		uploaded = self.upload()
		files = [{"url": uploaded.file_url}]
		sent = {"success": [self.phone], "errors": []}
		with messaging_settings(send_via_twilio=1), patch(TWILIO_SEND, return_value=sent) as send:
			result = api.send_message(room_id=self.room, content="Look", files=files)
		self.assertTrue(result["success"], result["error"])
		(link,) = send.call_args.kwargs["media_urls"]

		# Twilio has the link and no session.
		path, query = link.split("?")
		self.assertTrue(path.endswith("/api/method/messaging.messaging.api.chat.attachments.download"))
		args = dict(parse_qsl(query))
		self.assertTrue(self.fetch(query, args))
		self.assertEqual(frappe.local.response["filecontent"], "turn left")
		self.assertEqual(frappe.local.response["filename"], uploaded.file_name)
		# A changed link serves nothing, and neither does one whose time is up.
		with self.assertRaises(frappe.PermissionError):
			self.fetch(query.replace("file=", "file=x"), args)
		# Frappe reads arguments from a body too, which the signature does not cover.
		with self.assertRaises(frappe.PermissionError):
			self.fetch(query, args, data={"file": "another"})
		with (
			patch(
				"messaging.messaging.api.chat.attachments.time.time", return_value=int(args["expires"]) + 1
			),
			self.assertRaises(frappe.PermissionError),
		):
			self.fetch(query, args)

	def fetch(self, query: str, args: dict[str, str], data: dict[str, str] | None = None) -> bool:
		"""Request `download` as a guest. Returns whether it served a file."""
		frappe.local.response = frappe._dict()
		request = EnvironBuilder(path="/api/method/download", query_string=query, data=data).get_request()
		with as_user("Guest"), patch.object(frappe.local, "request", request, create=True):
			attachments.download(file=args["file"], expires=int(args["expires"]))
		return "filecontent" in frappe.local.response

	def test_files_a_text_message_cannot_carry_are_refused(self) -> None:
		uploaded = self.upload()
		file = {"url": uploaded.file_url}
		with patch(TWILIO_SEND) as send:
			with messaging_settings(send_via_twilio=0):
				self.assertFalse(api.send_message(room_id=self.room, content="", files=[file])["success"])
			with messaging_settings(send_via_twilio=1):
				self.assertFalse(
					api.send_message(room_id=self.room, content="", files=[file] * 11)["success"]
				)
				uploaded.db_set("file_size", attachments.MMS_MAX_BYTES + 1)
				self.assertFalse(api.send_message(room_id=self.room, content="", files=[file])["success"])
		send.assert_not_called()

	def test_send_message_to_an_invalid_room_fails(self) -> None:
		result = api.send_message(room_id="SMS", content="Hello")
		self.assertFalse(result["success"])

	def test_mark_messages_seen_marks_the_rooms_unseen_messages(self) -> None:
		a = make_communication(phone_no=self.phone)
		b = make_communication(phone_no=self.phone)
		self.assertEqual(api.mark_messages_seen(room_id=self.room), {"success": True, "count": 2})
		for comm in (a, b):
			self.assertEqual(frappe.db.get_value("Communication", comm.name, "seen"), 1)
		self.assertEqual(api.mark_messages_seen(room_id=self.room)["count"], 0)
		self.assertFalse(api.mark_messages_seen(room_id="")["success"])

	def test_archive_room_closes_every_message(self) -> None:
		comms = [make_communication(phone_no=self.phone) for _ in range(2)]
		self.assertEqual(api.archive_room(room_id=self.room)["count"], 2)
		for comm in comms:
			self.assertEqual(frappe.db.get_value("Communication", comm.name, "status"), "Closed")
		self.assertFalse(api.archive_room(room_id="")["success"])

	def test_delete_room_deletes_every_message(self) -> None:
		comms = [make_communication(phone_no=self.phone) for _ in range(2)]
		result = api.delete_room(room_id=self.room)
		self.assertEqual((result["success"], result["count"]), (True, 2))
		for comm in comms:
			self.assertFalse(frappe.db.exists("Communication", comm.name))
		self.assertFalse(api.delete_room(room_id="")["success"])

	def test_delete_room_leaves_an_address_that_contains_this_one(self) -> None:
		name = frappe.generate_hash(length=8)
		make_communication(medium="Email", sender=f"{name}@example.com")
		other = make_communication(
			medium="Email", sent_or_received="Sent", recipients=f"jim{name}@example.com"
		)

		self.assertEqual(api.delete_room(room_id=f"Email:{name}@example.com")["count"], 1)

		self.assertTrue(frappe.db.exists("Communication", other.name))

	def test_delete_room_reports_a_message_it_could_not_delete(self) -> None:
		comm = make_communication(phone_no=self.phone)
		with patch("frappe.delete_doc", side_effect=frappe.LinkExistsError("linked")):
			result = api.delete_room(room_id=self.room)
		self.assertFalse(result["success"])
		self.assertIn(comm.name, str(result["error"]))

	def test_delete_message_deletes_that_message_only(self) -> None:
		first = make_communication(phone_no=self.phone)
		second = make_communication(phone_no=self.phone)

		self.assertTrue(api.delete_message(name=first.name)["success"])

		self.assertFalse(frappe.db.exists("Communication", first.name))
		self.assertTrue(frappe.db.exists("Deleted Document", {"deleted_name": first.name}))
		self.assertTrue(frappe.db.exists("Communication", second.name))

	def test_delete_message_refuses_what_is_not_a_message(self) -> None:
		automated = make_communication(phone_no=self.phone, communication_type="Automated Message")
		for name in (automated.name, "missing"):
			with self.subTest(name):
				self.assertFalse(api.delete_message(name=name)["success"])
		self.assertTrue(frappe.db.exists("Communication", automated.name))

	def test_mark_room_unread_unsees_the_latest_received_message(self) -> None:
		older = make_communication(phone_no=self.phone, seen=1, communication_date="2026-01-01 09:00:00")
		latest = make_communication(phone_no=self.phone, seen=1, communication_date="2026-01-02 09:00:00")
		make_communication(
			phone_no=self.phone, sent_or_received="Sent", communication_date="2026-01-03 09:00:00"
		)

		self.assertTrue(api.mark_room_unread(room_id=self.room)["success"])

		self.assertEqual(frappe.db.get_value("Communication", latest.name, "seen"), 0)
		self.assertEqual(frappe.db.get_value("Communication", older.name, "seen"), 1)

	def test_a_room_with_nothing_received_is_neither_unread_nor_spam(self) -> None:
		make_communication(phone_no=self.phone, sent_or_received="Sent")
		for fn in (api.mark_room_unread, api.mark_room_spam):
			with self.subTest(fn.__name__):
				self.assertFalse(fn(room_id=self.room)["success"])

	def test_room_actions_refuse_an_invalid_room(self) -> None:
		for fn in (
			api.mark_room_unread,
			api.archive_room,
			api.unarchive_room,
			api.mark_room_spam,
			api.unmark_room_spam,
			api.delete_room,
		):
			with self.subTest(fn.__name__):
				self.assertFalse(fn(room_id="SMS:")["success"])


class TestFolders(ChatTestCase):
	"""Archived and spam conversations leave the inbox, and come back."""

	def folder_of(self, room_id: str) -> list[str]:
		search = room_id.split(":")[1]
		return [
			folder
			for folder in ("Inbox", "Archived", "Spam")
			if room_id in [r["roomId"] for r in api.get_rooms(search=search, folder=folder)["rooms"]]
		]

	def test_an_archived_room_returns_when_a_message_arrives(self) -> None:
		make_communication(phone_no=self.phone, communication_date="2026-01-01 09:00:00")
		self.assertEqual(self.folder_of(self.room), ["Inbox"])

		api.archive_room(room_id=self.room)
		self.assertEqual(self.folder_of(self.room), ["Archived"])
		self.assertIn(self.room, [r["roomId"] for r in api.get_rooms(search=self.phone)["rooms"]])

		make_communication(phone_no=self.phone, communication_date="2026-01-02 09:00:00")
		self.assertEqual(self.folder_of(self.room), ["Inbox"])

	def test_unarchive_room_gives_each_message_a_status_again(self) -> None:
		answered = make_communication(phone_no=self.phone, communication_date="2026-01-01 09:00:00")
		sent = make_communication(
			phone_no=self.phone, sent_or_received="Sent", communication_date="2026-01-02 09:00:00"
		)
		waiting = make_communication(phone_no=self.phone, communication_date="2026-01-03 09:00:00")
		api.archive_room(room_id=self.room)

		self.assertEqual(api.unarchive_room(room_id=self.room)["count"], 3)

		self.assertEqual(self.folder_of(self.room), ["Inbox"])
		for comm, status in ((answered, "Replied"), (sent, "Linked"), (waiting, "Open")):
			self.assertEqual(frappe.db.get_value("Communication", comm.name, "status"), status)

	def test_an_email_senders_later_messages_are_spam_until_it_is_unmarked(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		room = f"Email:{email}"
		make_communication(medium="Email", sender=email)
		unread = api.get_unread_count()

		self.assertTrue(api.mark_room_spam(room_id=room)["success"])
		self.assertEqual(self.folder_of(room), ["Spam"])
		self.assertEqual(api.get_unread_count(), unread - 1)
		later = make_communication(medium="Email", sender=email)
		self.assertEqual(later.email_status, "Spam")

		api.unmark_room_spam(room_id=room)
		self.assertEqual(self.folder_of(room), ["Inbox"])
		self.assertNotEqual(make_communication(medium="Email", sender=email).email_status, "Spam")

		api.mark_room_spam(room_id=room)
		self.assertEqual(frappe.db.count("Email Rule", {"email_id": email, "is_spam": 1}), 1)

	def test_a_spam_senders_message_notifies_nobody(self) -> None:
		email = f"{frappe.generate_hash(length=8)}@example.com"
		make_communication(phone_no=self.phone)
		make_communication(medium="Email", sender=email)
		api.mark_room_spam(room_id=self.room)
		api.mark_room_spam(room_id=f"Email:{email}")

		with patch.object(api, "_send_push_for_received") as push:
			make_communication(phone_no=self.phone)
			make_communication(medium="Email", sender=email)
			push.assert_not_called()
			make_communication(phone_no=unique_phone())
			push.assert_called_once()


class TestNotifications(ChatTestCase):
	def test_a_new_communication_is_published_to_the_communication_room(self) -> None:
		with patch("frappe.publish_realtime") as publish:
			comm = make_communication(phone_no=self.phone)
		event = next(c for c in publish.call_args_list if c.args and c.args[0] == "new_communication")
		self.assertEqual(event.kwargs["room"], get_doctype_room("Communication"))
		self.assertEqual(event.args[1]["name"], comm.name)

	def test_a_comment_is_not_published(self) -> None:
		doc = frappe._dict(communication_type="Comment")
		with patch("frappe.publish_realtime") as publish:
			api.notify_new_communication(doc)
		publish.assert_not_called()

	def test_a_received_message_notifies_only_subscribers_who_can_read_it(self) -> None:
		reader = make_user(roles=("System Manager",))
		outsider = make_user()
		for user in (reader, outsider, "Guest"):
			frappe.get_doc(
				{
					"doctype": "Push Subscription",
					"user": user,
					"endpoint": f"https://push.example.com/{frappe.generate_hash(length=8)}",
					"subscription_json": "{}",
				}
			).insert(ignore_permissions=True)
		contact = make_contact(phone=self.phone)

		with patch("messaging.messaging.api.chat.push.send_push_to_user", return_value=1) as push:
			api._send_push_for_received(
				doc_name="COMM-1",
				sender=self.phone,
				phone_no=self.phone,
				content="<b>Running late</b>" + "!" * 300,
				medium="SMS",
			)

		users = [c.kwargs["user"] for c in push.call_args_list]
		self.assertIn(reader, users)
		self.assertNotIn(outsider, users)
		self.assertNotIn("Guest", users)
		call = next(c for c in push.call_args_list if c.kwargs["user"] == reader)
		self.assertEqual(call.kwargs["title"], contact.full_name)
		self.assertTrue(call.kwargs["body"].startswith("Running late"))
		self.assertTrue(call.kwargs["body"].endswith("..."))

	def test_a_failed_push_is_logged_and_the_rest_continue(self) -> None:
		reader = make_user(roles=("System Manager",))
		frappe.get_doc(
			{
				"doctype": "Push Subscription",
				"user": reader,
				"endpoint": f"https://push.example.com/{frappe.generate_hash(length=8)}",
				"subscription_json": "{}",
			}
		).insert(ignore_permissions=True)
		email = f"{frappe.generate_hash(length=8)}@example.com"
		with (
			patch("messaging.messaging.api.chat.push.send_push_to_user", side_effect=RuntimeError("boom")),
			patch("frappe.log_error") as log_error,
		):
			api._send_push_for_received(
				doc_name="COMM-2", sender=email, phone_no="", content="Hi", medium="Email", subject="Hello"
			)
		log_error.assert_called()


class TestPermissions(ChatTestCase):
	"""A user who may not read Communication reaches none of them through the chat."""

	def test_a_website_user_is_refused_every_endpoint(self) -> None:
		user = make_user()
		calls: list[tuple[Any, dict[str, Any]]] = [
			(api.get_current_user, {}),
			(api.get_rooms, {}),
			(api.get_messages, {"room_id": self.room}),
			(api.search_rooms, {"query": "x"}),
			(api.get_unread_count, {}),
			(api.get_unread_counts, {}),
			(api.get_room, {"room_id": self.room}),
			(api.search_recipients, {"txt": "x"}),
			(api.send_message, {"room_id": self.room, "content": "x"}),
			(api.mark_messages_seen, {"room_id": self.room}),
			(api.archive_room, {"room_id": self.room}),
			(api.delete_room, {"room_id": self.room}),
			(api.mark_room_unread, {"room_id": self.room}),
			(api.unarchive_room, {"room_id": self.room}),
			(api.mark_room_spam, {"room_id": self.room}),
			(api.unmark_room_spam, {"room_id": self.room}),
			(api.delete_message, {"name": "x"}),
		]
		with as_user(user):
			for fn, kwargs in calls:
				with self.subTest(fn.__name__), self.assertRaises(frappe.PermissionError):
					fn(**kwargs)

	def test_an_inbox_user_reads_but_cannot_archive(self) -> None:
		make_communication(phone_no=self.phone)
		user = make_user(roles=("Inbox User",))
		with as_user(user):
			self.assertIn(self.room, [r["roomId"] for r in api.get_rooms(search=self.phone)["rooms"]])
			self.assertEqual(api.mark_messages_seen(room_id=self.room)["count"], 1)
			self.assertEqual(api.mark_room_unread(room_id=self.room)["count"], 1)
			for fn in (api.archive_room, api.unarchive_room, api.mark_room_spam, api.unmark_room_spam):
				with self.subTest(fn.__name__), self.assertRaises(frappe.PermissionError):
					fn(room_id=self.room)


class TestRequestContract(IntegrationTestCase):
	"""The endpoints that change data accept POST only: frappe rolls back a GET's writes."""

	def test_mutating_endpoints_are_post_only(self) -> None:
		from messaging.messaging.api.chat import push
		from messaging.messaging.custom import contact
		from messaging.messaging.doctype.group_text_message.group_text_message import GroupTextMessage
		from messaging.messaging.doctype.messaging_settings.messaging_settings import MessagingSettings
		from messaging.messaging.report.contact_spreadsheet import contact_spreadsheet

		for fn in (
			api.send_message,
			api.mark_messages_seen,
			api.archive_room,
			api.delete_room,
			api.mark_room_unread,
			api.unarchive_room,
			api.mark_room_spam,
			api.unmark_room_spam,
			api.delete_message,
			push.get_vapid_public_key,
			push.save_push_subscription,
			push.remove_push_subscription,
			contact.bulk_add_to_group,
			contact.bulk_remove_from_group,
			contact.Contact.add_to_group,
			contact.Contact.remove_from_group,
			contact_spreadsheet.update_contact,
			contact_spreadsheet.update_contacts,
			GroupTextMessage.send_text_message,
			MessagingSettings.generate_vapid_keys,
		):
			with self.subTest(fn.__qualname__):
				# A list in older Frappe 16 releases, a tuple in newer ones.
				self.assertEqual(list(frappe.allowed_http_methods_for_whitelisted_func[fn]), ["POST"])
		for fn in (
			api.get_rooms,
			api.get_messages,
			push.get_push_subscription_status,
			api.get_room,
			api.search_recipients,
			api.get_unread_counts,
		):
			with self.subTest(fn.__qualname__):
				self.assertIn("GET", frappe.allowed_http_methods_for_whitelisted_func[fn])

	def test_a_get_to_a_mutating_endpoint_is_refused(self) -> None:
		from frappe.handler import is_valid_http_method

		request = MagicMock(method="GET")
		with patch.object(frappe.local, "request", request, create=True):
			with self.assertRaises(frappe.PermissionError):
				is_valid_http_method(api.delete_room)
			is_valid_http_method(api.get_rooms)
