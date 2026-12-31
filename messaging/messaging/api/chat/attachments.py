# Copyright (c) 2026, Avunu LLC and contributors
# For license information, please see license.txt

"""The files of a message: the ones the reply box sends, and the ones a conversation shows.

The reply box uploads each file through frappe's `upload_file` as a private File, then sends its
`file_url` with the message. An e-mail carries the files themselves. A text message carries links to
them, which Twilio fetches: `download` serves a private file to whoever holds its signed link, for
as long as the link lasts.
"""

import mimetypes
import time
from typing import cast

import frappe
from frappe import _
from frappe.core.doctype.file.file import File
from frappe.core.doctype.file.utils import find_file_by_url
from frappe.query_builder import DocType
from frappe.utils import cint, get_url
from frappe.utils.verified_command import get_signed_params, verify_request

from messaging.messaging.api.chat.types import MessageFile

# What Twilio takes in one message.
MMS_MAX_FILES = 10
MMS_MAX_BYTES = 5 * 1024 * 1024
# Twilio fetches a message's media when it sends it, which a queue can hold back for hours.
LINK_SECONDS = 24 * 60 * 60


def resolve_files(files: list) -> list[File]:
	"""
	The File of each attachment a caller names by its `url`, if the session user may read it.

	Raises:
		frappe.PermissionError: One of them does not exist, or is not the user's to send
	"""
	resolved: list[File] = []
	for file in files:
		url = file.get("url") if isinstance(file, dict) else None
		found = find_file_by_url(url) if url else None
		if not found or found.is_folder:
			raise frappe.PermissionError(_("An attached file was not found. Attach it again."))
		resolved.append(cast(File, frappe.get_doc("File", str(found.name))))
	return resolved


def sms_files_error(files: list[File]) -> str | None:
	"""Why these files cannot go out by text message, or None when they can."""
	if not files:
		return None
	if not frappe.db.get_single_value("Messaging Settings", "send_via_twilio"):
		return _("Files can be sent by text message only through Twilio. Turn it on in Messaging Settings.")
	if len(files) > MMS_MAX_FILES:
		return _("A text message can carry at most {0} files").format(MMS_MAX_FILES)
	if sum(cint(file.file_size) for file in files) > MMS_MAX_BYTES:
		return _("The files of a text message can be at most {0} MB together").format(
			MMS_MAX_BYTES // 1024**2
		)
	return None


def attach_files(files: list[File], communication: str) -> list[str]:
	"""Attach files to a Communication, and return the names of its File records."""
	names: list[str] = []
	for file in files:
		if not file.attached_to_name and file.owner == frappe.session.user:
			# The upload the reply box made for this message.
			attached = file
			attached.attached_to_doctype = "Communication"
			attached.attached_to_name = communication
			attached.save(ignore_permissions=True)
		else:
			# It belongs elsewhere: the message gets a record of its own of the same file.
			attached = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": file.file_name,
					"file_url": file.file_url,
					"is_private": file.is_private,
					"attached_to_doctype": "Communication",
					"attached_to_name": communication,
				}
			).insert(ignore_permissions=True)
		names.append(str(attached.name))
	return names


def message_files(communication: str) -> list[MessageFile]:
	"""The files of a Communication, as the chat shows them."""
	FileTable = DocType("File")
	attachments = (
		frappe.qb.from_(FileTable)
		.select(FileTable.file_name, FileTable.file_url, FileTable.file_size)
		.where(FileTable.attached_to_doctype == "Communication")
		.where(FileTable.attached_to_name == communication)
		.orderby(FileTable.creation)
		.run(as_dict=True)
	)
	files: list[MessageFile] = []
	for attachment in attachments:
		name = attachment.file_name or "attachment"
		files.append(
			{
				"name": name,
				"type": mimetypes.guess_type(name)[0] or "application/octet-stream",
				"extension": name.rsplit(".", 1)[-1].lower() if "." in name else "",
				"url": get_url(attachment.file_url or ""),
				"size": cint(attachment.file_size),
			}
		)
	return files


# Twilio has no session. `verify_request` takes only a signed link, and no request with a body, which
# could name another file.
@frappe.whitelist(allow_guest=True, methods=["GET"])  # nosemgrep: guest-whitelisted-method
def download(file: str, expires: int) -> None:
	"""
	Serve a file to the holder of a `signed_link`, as Twilio is when it sends a file by text message.

	Args:
		file: The File
		expires: When the link ends, in seconds since 1970. The signature covers both
	"""
	if not verify_request():
		frappe.throw(_("This link is not valid"), frappe.PermissionError)
	if cint(expires) < time.time():
		frappe.throw(_("This link has expired"), frappe.PermissionError)
	doc = cast(File, frappe.get_doc("File", file))
	name = doc.file_name or str(doc.name)
	frappe.local.response.update(
		{
			"type": "download",
			"filename": name,
			"filecontent": doc.get_content(),
			"content_type": mimetypes.guess_type(name)[0] or "application/octet-stream",
			"display_content_as": "attachment",
		}
	)


def signed_link(file: File) -> str:
	"""A link that serves this file to anyone who has it, for LINK_SECONDS."""
	params = get_signed_params({"file": file.name, "expires": int(time.time()) + LINK_SECONDS})
	return get_url(f"/api/method/{download.__module__}.{download.__name__}?{params}")
