// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The chat's host in the desk: its calls, its panel and its dialogs. */

import type { CommunicationComposer, FrappeDoc } from "frappe-types";
import type { ChatPermissions } from "./actions";
import type { Host, Tone } from "./host";
import { plainText } from "./adapter";
import type { EmailDraft, NewCommunication, Room } from "./types";
import { uploadFile } from "./upload";

const PANEL_BUNDLE = "side_panel.bundle.js";

/**
 * Shows a document in the desk's side panel, read-only unless an app such as Data Steward makes
 * it editable. Frappe has the panel from 16.50; before that the form opens in a new tab.
 */
async function openInSidePanel(doctype: string, name: string): Promise<void> {
	if (PANEL_BUNDLE in (frappe.boot.assets_json ?? {})) {
		await frappe.require(PANEL_BUNDLE);
		frappe.ui.get_side_panel?.().open(doctype, name);
		return;
	}
	window.open(frappe.utils.get_form_link(doctype, name), "_blank", "noopener");
}

/** Opens the desk's quick entry for a contact with a conversation's address or number filled in. */
async function createContact(room: Room, created: (name: string) => void): Promise<void> {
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

/**
 * Continues an e-mail in the desk's e-mail dialog, which has Cc, Bcc, templates and scheduling.
 * Resolves to whether it opened.
 */
async function openEmailDialog(draft: EmailDraft): Promise<boolean> {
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

const INDICATORS: Record<Tone, string> = { success: "green", error: "red", warning: "orange", info: "blue" };

/** Shows text. An alert takes HTML, which an address or a file's name must not become. */
function notify(message: string, tone: Tone): void {
	frappe.show_alert({
		message: frappe.utils.escape_html(plainText(message)),
		indicator: INDICATORS[tone],
	});
}

export const deskHost: Host = {
	standalone: false,
	get user() {
		return frappe.session.user ?? "";
	},
	get permissions(): ChatPermissions {
		return {
			create: frappe.model.can_create("Communication"),
			write: frappe.model.can_write("Communication"),
			delete: frappe.model.can_delete("Communication"),
			createContact: frappe.model.can_create("Contact"),
		};
	},
	// frappe.call shows the server's own messages.
	call: async <T>(method: string, args?: Record<string, unknown>) =>
		(await frappe.call<T>({ method, args })).message as T,
	recall: () => Promise.resolve(undefined),
	takeFile: (file) => uploadFile(file, frappe.csrf_token),
	notify,
	confirm: (question) =>
		new Promise((resolve) => {
			frappe.confirm(
				question,
				() => resolve(true),
				() => resolve(false),
			);
		}),
	copy: (text) => frappe.utils.copy_to_clipboard(text),
	listen({ newCommunication }) {
		const listener = (comm: NewCommunication): void => newCommunication(comm);
		// new_communication is published to the Communication doctype room, which frappe lets
		// a socket join only when its user can read Communication.
		frappe.realtime.doctype_subscribe("Communication");
		frappe.realtime.on("new_communication", listener);
		return () => frappe.realtime.off("new_communication", listener);
	},
	showChat: () => void frappe.set_route("List", "Communication", "Chat"),
	openDocument: (doctype, name) =>
		void window.open(frappe.utils.get_form_link(doctype, name), "_blank", "noopener"),
	previewDocument: openInSidePanel,
	createContact,
	openEmailDialog,
};
