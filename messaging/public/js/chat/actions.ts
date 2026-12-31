// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * What can be done with a conversation and with a message.
 *
 * The component's own dropdowns and the right-click menu both list these, so they always offer
 * the same things.
 */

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

export type MessageActionId = "reply" | "copy" | "viewDetails" | "openCommunication" | "delete";

export interface MenuItem<Id extends string = string> {
	id: Id;
	label: string;
	/** A lucide icon of the desk's own sprite. */
	menuIcon: string;
	/** Set apart and drawn in red. */
	danger?: boolean;
}

/** What the session user may do with Communications. */
export interface ChatPermissions {
	create: boolean;
	write: boolean;
	delete: boolean;
}

/**
 * @param room The conversation the menu is for. Without one (the component shares one list among
 * its dropdowns) the list offers what fits any conversation of the folder.
 */
export function roomActions(folder: RoomFolder, can: ChatPermissions, room?: Room): MenuItem<RoomActionId>[] {
	const items: MenuItem<RoomActionId>[] = [
		{ id: "openContact", label: __("Contact Details"), menuIcon: "contact" },
	];
	if (room?.unreadCount) {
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

export function messageActions(can: ChatPermissions, message?: Message): MenuItem<MessageActionId>[] {
	const items: MenuItem<MessageActionId>[] = [];
	if (can.create) items.push({ id: "reply", label: __("Reply"), menuIcon: "reply" });
	if (!message || message.content) {
		items.push({ id: "copy", label: __("Copy Text"), menuIcon: "copy" });
	}
	items.push(
		{ id: "viewDetails", label: __("View Details"), menuIcon: "info" },
		{ id: "openCommunication", label: __("Open Communication"), menuIcon: "external-link" },
	);
	if (can.delete) {
		items.push({ id: "delete", label: __("Delete Message"), menuIcon: "trash-2", danger: true });
	}
	return items;
}
