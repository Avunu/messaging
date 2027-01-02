// Copyright (c) 2025, Avunu LLC
// License: MIT. See license.txt

/**
 * API client for the Messaging Chat interface.
 * Provides typed wrappers around Frappe API calls.
 */

import { host } from "./host";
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
 * Call one of the chat's endpoints.
 */
async function apiCall<T>(
	method: string,
	args: Record<string, unknown> = {},
	options?: { quiet?: boolean },
): Promise<T> {
	try {
		const message = await host().call<T | undefined>(`${API_BASE}.${method}`, args, options);
		// Every chat endpoint returns a value, so a missing message is a server fault.
		if (message === undefined) throw new Error(`${method} returned no message`);
		return message;
	} catch (error) {
		console.error(`API call failed: ${method}`, error);
		throw error;
	}
}

const recall = <T>(method: string, args: Record<string, unknown>): Promise<T | undefined> =>
	host().recall<T>(`${API_BASE}.${method}`, args);

/**
 * Get current logged-in user information.
 */
export async function getCurrentUser(): Promise<CurrentUser> {
	return apiCall<CurrentUser>("get_current_user");
}

interface RoomsQuery {
	page?: number;
	limit?: number;
	search?: string;
	medium?: CommunicationMedium | "All";
	folder?: RoomFolder | "All";
	unread?: boolean;
}

const roomsArgs = (options: RoomsQuery): Record<string, unknown> => ({
	page: options.page ?? 1,
	limit: options.limit ?? 20,
	search: options.search ?? "",
	medium: options.medium ?? "All",
	folder: options.folder ?? "Inbox",
	unread: options.unread ? 1 : 0,
});

/** The user as the device last saw them, if it keeps that. */
export const recallCurrentUser = (): Promise<CurrentUser | undefined> => recall("get_current_user", {});

/**
 * Get list of chat rooms (conversation threads).
 */
export async function getRooms(options: RoomsQuery = {}): Promise<RoomsResponse> {
	return apiCall<RoomsResponse>("get_rooms", roomsArgs(options));
}

/** The list as the device last saw it, if it keeps it. */
export const recallRooms = (options: RoomsQuery): Promise<RoomsResponse | undefined> =>
	recall("get_rooms", roomsArgs(options));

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

interface MessagesQuery {
	room_id: string;
	page?: number;
	limit?: number;
	before_id?: string;
}

const messagesArgs = (options: MessagesQuery): Record<string, unknown> => ({
	room_id: options.room_id,
	page: options.page ?? 1,
	limit: options.limit ?? 50,
	before_id: options.before_id ?? "",
});

/**
 * Get messages for a specific room.
 */
export async function getMessages(options: MessagesQuery): Promise<MessagesResponse> {
	return apiCall<MessagesResponse>("get_messages", messagesArgs(options));
}

/** A room's messages as the device last saw them, if it keeps them. */
export const recallMessages = (options: MessagesQuery): Promise<MessagesResponse | undefined> =>
	recall("get_messages", messagesArgs(options));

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
export async function markMessagesSeen(
	room_id: string,
	options?: { quiet?: boolean },
): Promise<MarkSeenResponse> {
	return apiCall<MarkSeenResponse>("mark_messages_seen", { room_id }, options);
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
