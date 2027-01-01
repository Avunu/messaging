// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The desk's own panel and dialogs, which the chat opens instead of having some of its own. */

import type { CommunicationComposer, FrappeDoc } from "frappe-types";
import type { MessageFile, Room } from "./types";

const PANEL_BUNDLE = "side_panel.bundle.js";

/**
 * Shows a document in the desk's side panel, read-only unless an app such as Data Steward makes
 * it editable. Frappe has the panel from 16.50; before that the form opens in a new tab.
 */
export async function openInSidePanel(doctype: string, name: string): Promise<void> {
	if (PANEL_BUNDLE in (frappe.boot.assets_json ?? {})) {
		await frappe.require(PANEL_BUNDLE);
		frappe.ui.get_side_panel?.().open(doctype, name);
		return;
	}
	window.open(frappe.utils.get_form_link(doctype, name), "_blank", "noopener");
}

/** Opens the desk's quick entry for a contact with a conversation's address or number filled in. */
export async function createContact(room: Room, created: (name: string) => void): Promise<void> {
	await frappe.model.with_doctype("Contact");
	const doc = frappe.model.get_new_doc("Contact");

	// Without a contact a conversation is named after its sender, or else after the address.
	const address = room.emailId || room.phoneNo || "";
	if (room.roomName !== address && !room.roomName.includes("@")) {
		const [first, ...rest] = room.roomName.split(" ");
		Object.assign(doc, { first_name: first, last_name: rest.join(" ") });
	}
	if (room.emailId) {
		Object.assign(frappe.model.add_child(doc, "Contact Email", "email_ids"), {
			email_id: room.emailId,
			is_primary: 1,
		});
	}
	if (room.phoneNo) {
		Object.assign(frappe.model.add_child(doc, "Contact Phone", "phone_nos"), {
			phone: room.phoneNo,
			is_primary_phone: 1,
			is_primary_mobile_no: 1,
		});
	}
	await frappe.ui.form.make_quick_entry(
		"Contact",
		(saved) => created(String((saved as FrappeDoc).name)),
		null,
		doc,
		true,
	);
}

export interface EmailDraft {
	recipients: string;
	subject: string;
	content: string;
	files: MessageFile[];
	/** The Communication it answers. */
	answers?: string;
}

/**
 * Continues an e-mail in the desk's e-mail dialog, which has Cc, Bcc, templates and scheduling.
 * Resolves to whether it opened.
 */
export async function openEmailDialog(draft: EmailDraft): Promise<boolean> {
	const Composer = frappe.views.CommunicationComposer;
	if (!Composer) return false;
	const last = draft.answers ? await frappe.db.get_doc("Communication", draft.answers) : null;
	const composer = new Composer({
		title: draft.subject || __("New Email"),
		recipients: draft.recipients,
		subject: draft.subject,
		message: draft.content,
		...(last && {
			is_a_reply: true,
			last_email: {
				...last,
				sender: String(last.sender ?? ""),
				recipients: String(last.recipients ?? ""),
			},
		}),
	}) as CommunicationComposer & { render_attachment_rows: (attachment: object) => void };
	// The recipient is known: a focused To field would lay its suggestions over the message.
	Object.assign(composer.dialog, { no_focus: true });
	for (const file of draft.files) {
		if (!file.docname) continue;
		const attachment = {
			name: file.docname,
			file_name: file.name,
			file_url: file.url,
			file_size: file.size,
		};
		(composer.attachments ??= []).push(attachment);
		composer.render_attachment_rows(attachment);
	}
	return true;
}
