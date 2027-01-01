// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * What can be done with a conversation and with a message.
 *
 * The right-click menu and the menu buttons both list these, so they always offer the same
 * things.
 */

import type { IconName } from "./icons.ts";
import type { Message, Room, RoomFolder } from "./types.ts";

export type RoomActionId =
	| "openContact"
	| "markRead"
	| "markUnread"
	| "archive"
	| "unarchive"
	| "markSpam"
	| "unmarkSpam"
	| "delete";

export type MessageActionId =
	| "retry"
	| "discard"
	| "reply"
	| "copy"
	| "viewDetails"
	| "openCommunication"
	| "delete";

export interface MenuItem<Id extends string = string> {
	id: Id;
	label: string;
	menuIcon: IconName;
	/** Set apart and drawn in red. */
	danger?: boolean;
}

/** Where a menu opens, in the window's pixels. */
export interface MenuPlace {
	x: number;
	y: number;
}

/** What the session user may do with Communications, and whether they may add a Contact. */
export interface ChatPermissions {
	create: boolean;
	write: boolean;
	delete: boolean;
	createContact: boolean;
}

/** The actions of a message that has not left the device. */
function queuedActions(message: Message): MenuItem<MessageActionId>[] {
	const items: MenuItem<MessageActionId>[] = [
		{ id: "retry", label: __("Send Now"), menuIcon: "rotate-cw" },
		{ id: "discard", label: __("Discard Message"), menuIcon: "trash-2", danger: true },
	];
	if (message.content) items.splice(1, 0, { id: "copy", label: __("Copy Text"), menuIcon: "copy" });
	return items;
}

export function roomActions(folder: RoomFolder, can: ChatPermissions, room: Room): MenuItem<RoomActionId>[] {
	const items: MenuItem<RoomActionId>[] = [];
	if (room.contactName) {
		items.push({ id: "openContact", label: __("Contact Details"), menuIcon: "contact" });
	} else if (can.createContact) {
		items.push({ id: "openContact", label: __("Create Contact"), menuIcon: "user-plus" });
	}
	if (room.unreadCount) {
		items.push({ id: "markRead", label: __("Mark as Read"), menuIcon: "mail-open" });
	} else {
		items.push({ id: "markUnread", label: __("Mark as Unread"), menuIcon: "mail" });
	}
	if (can.write) {
		if (folder === "Inbox") {
			items.push({ id: "archive", label: __("Archive Conversation"), menuIcon: "archive" });
		}
		if (folder === "Archived") {
			items.push({ id: "unarchive", label: __("Move to Inbox"), menuIcon: "archive-restore" });
		}
		if (folder === "Spam") {
			items.push({ id: "unmarkSpam", label: __("Not Spam"), menuIcon: "shield-check" });
		} else {
			items.push({ id: "markSpam", label: __("Mark as Spam"), menuIcon: "shield-alert" });
		}
	}
	if (can.delete) {
		items.push({ id: "delete", label: __("Delete Conversation"), menuIcon: "trash-2", danger: true });
	}
	return items;
}

/** @param canPreview Whether the page can show a document beside the chat. */
export function messageActions(
	can: ChatPermissions,
	message: Message,
	canPreview: boolean,
): MenuItem<MessageActionId>[] {
	if (message.queued) return queuedActions(message);
	const items: MenuItem<MessageActionId>[] = [];
	if (can.create) items.push({ id: "reply", label: __("Reply"), menuIcon: "reply" });
	if (message.content) {
		items.push({ id: "copy", label: __("Copy Text"), menuIcon: "copy" });
	}
	if (canPreview) items.push({ id: "viewDetails", label: __("View Details"), menuIcon: "info" });
	items.push({ id: "openCommunication", label: __("Open Communication"), menuIcon: "external-link" });
	if (can.delete) {
		items.push({ id: "delete", label: __("Delete Message"), menuIcon: "trash-2", danger: true });
	}
	return items;
}
