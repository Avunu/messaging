// Copyright (c) 2025, Avunu LLC
// License: MIT. See license.txt

/**
 * API client for the Messaging Chat interface.
 * Provides typed wrappers around Frappe API calls.
 */

import type {
	ActionResponse,
	CurrentUser,
	MarkSeenResponse,
	MessagesResponse,
	Recipient,
	Room,
	RoomFolder,
	RoomsResponse,
	SendMessageResponse,
	CommunicationMedium,
	MessageFile,
} from "./types";

const API_BASE = "messaging.messaging.api.chat.api";

/**
 * Make a Frappe API call with error handling.
 */
async function apiCall<T>(method: string, args: Record<string, unknown> = {}): Promise<T> {
	try {
		const response = await frappe.call<T>({
			method: `${API_BASE}.${method}`,
			args,
		});
		// Every chat endpoint returns a value, so a missing message is a server fault.
		if (response.message === undefined) {
			throw new Error(`${method} returned no message`);
		}
		return response.message;
	} catch (error) {
		console.error(`API call failed: ${method}`, error);
		throw error;
	}
}

/**
 * Get current logged-in user information.
 */
export async function getCurrentUser(): Promise<CurrentUser> {
	return apiCall<CurrentUser>("get_current_user");
}

/**
 * Get list of chat rooms (conversation threads).
 */
export async function getRooms(
	options: {
		page?: number;
		limit?: number;
		search?: string;
		medium?: CommunicationMedium | "All";
		folder?: RoomFolder | "All";
		unread?: boolean;
	} = {},
): Promise<RoomsResponse> {
	return apiCall<RoomsResponse>("get_rooms", {
		page: options.page ?? 1,
		limit: options.limit ?? 20,
		search: options.search ?? "",
		medium: options.medium ?? "All",
		folder: options.folder ?? "Inbox",
		unread: options.unread ? 1 : 0,
	});
}

/**
 * Get the room with one address or number, whether it has messages yet or not.
 */
export async function getRoom(room_id: string): Promise<Room> {
	return apiCall<Room>("get_room", { room_id });
}

/**
 * Get the addresses and numbers of the contacts that match.
 */
export async function searchRecipients(txt: string): Promise<Recipient[]> {
	return apiCall<Recipient[]>("search_recipients", { txt });
}

/**
 * Get messages for a specific room.
 */
export async function getMessages(options: {
	room_id: string;
	page?: number;
	limit?: number;
	before_id?: string;
}): Promise<MessagesResponse> {
	return apiCall<MessagesResponse>("get_messages", {
		room_id: options.room_id,
		page: options.page ?? 1,
		limit: options.limit ?? 50,
		before_id: options.before_id ?? "",
	});
}

/**
 * Send a new message in a conversation.
 */
export async function sendMessage(options: {
	room_id: string;
	content: string;
	files?: MessageFile[];
	reply_message_id?: string;
	subject?: string;
}): Promise<SendMessageResponse> {
	return apiCall<SendMessageResponse>("send_message", {
		room_id: options.room_id,
		content: options.content,
		files: options.files ?? [],
		reply_message_id: options.reply_message_id ?? "",
		subject: options.subject ?? "",
	});
}

/**
 * Mark all messages in a room as seen.
 */
export async function markMessagesSeen(room_id: string): Promise<MarkSeenResponse> {
	return apiCall<MarkSeenResponse>("mark_messages_seen", { room_id });
}

/** An endpoint that acts on one conversation. */
export type RoomEndpoint =
	| "mark_room_unread"
	| "archive_room"
	| "unarchive_room"
	| "mark_room_spam"
	| "unmark_room_spam"
	| "delete_room";

export async function actOnRoom(endpoint: RoomEndpoint, room_id: string): Promise<ActionResponse> {
	return apiCall<ActionResponse>(endpoint, { room_id });
}

/**
 * Delete one message.
 */
export async function deleteMessage(name: string): Promise<ActionResponse> {
	return apiCall<ActionResponse>("delete_message", { name });
}

/**
 * Count the unread messages of each medium.
 */
export async function getUnreadCounts(): Promise<Partial<Record<CommunicationMedium, number>>> {
	return apiCall("get_unread_counts");
}
