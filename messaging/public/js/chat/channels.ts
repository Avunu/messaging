// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The folders and channels the chat is divided into, and the channel an address belongs to. */

import type { IconName } from "./icons.ts";
import type { CommunicationMedium, RoomFolder } from "./types.ts";

interface Entry<Id extends string> {
	id: Id;
	label: string;
	icon: IconName;
}

export const FOLDERS: Entry<RoomFolder>[] = [
	{ id: "Inbox", label: __("Inbox"), icon: "inbox" },
	{ id: "Archived", label: __("Archived"), icon: "archive" },
	{ id: "Spam", label: __("Spam"), icon: "shield-alert" },
];

export const CHANNELS: Entry<CommunicationMedium>[] = [
	{ id: "Email", label: __("Email"), icon: "mail" },
	{ id: "SMS", label: __("SMS"), icon: "message-square" },
	{ id: "Phone", label: __("Phone"), icon: "phone" },
];

/** A number of unread messages, as a badge has room for. */
export const badge = (count = 0): string => (count > 99 ? "99+" : String(count));

export const totalUnread = (counts: Partial<Record<CommunicationMedium, number>>): number =>
	Object.values(counts).reduce((sum, count) => sum + (count ?? 0), 0);

export const folderLabel = (id: RoomFolder): string => FOLDERS.find((one) => one.id === id)?.label ?? id;
export const channelLabel = (id: CommunicationMedium): string =>
	CHANNELS.find((one) => one.id === id)?.label ?? __(id);

interface TypedRecipient {
	roomId: string;
	medium: "Email" | "SMS";
	address: string;
}

/** The recipient that typed text is, when it is a whole address or number. The server checks it. */
export function typedRecipient(text: string): TypedRecipient | null {
	const address = text.trim();
	if (/^[^\s@,;:]+@[^\s@,;:]+\.[^\s@,;:]+$/.test(address)) {
		return { roomId: `Email:${address}`, medium: "Email", address };
	}
	if (/^\+?[\d\s().-]+$/.test(address) && address.replace(/\D/g, "").length >= 7) {
		return { roomId: `SMS:${address}`, medium: "SMS", address };
	}
	return null;
}

/** A subject without its reply and forward prefixes, as _base_subject (api/chat/send.py) has it. */
const baseSubject = (subject: string): string =>
	subject
		.replace(/^(\s*(re|fwd?)\s*:)+/i, "")
		.trim()
		.toLowerCase();

/** Whether an e-mail's subject starts a new thread rather than answer one, as send_message decides. */
export const startsThread = (subject: string, answered: string): boolean =>
	Boolean(subject && answered) && baseSubject(subject) !== baseSubject(answered);

/** The subject of an answer to an e-mail, as send_message (api/chat/send.py) makes it. */
export const replySubject = (subject: string): string =>
	/^\s*re\s*:/i.test(subject) ? subject : `Re: ${subject}`;
