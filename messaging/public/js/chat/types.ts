// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * What the chat endpoints take and return (messaging/messaging/api/chat/types.py).
 *
 * These follow Frappe's Communication doctype. adapter.ts maps them to the chat component's own
 * types, so nothing here depends on that component.
 */

export type CommunicationMedium = "Email" | "SMS" | "Phone" | "Chat" | "Other";
export type SentOrReceived = "Sent" | "Received";

/** Which conversations get_rooms lists. */
export type RoomFolder = "Inbox" | "Archived" | "Spam";

export interface UserStatus {
	state: "online" | "offline";
	lastChanged: string;
}

export interface RoomUser {
	_id: string;
	username: string;
	avatar: string;
	status: UserStatus;
}

export interface MessageFile {
	name: string;
	type: string;
	extension: string;
	url: string;
	size?: number;
	/** The File's name, of one just uploaded. */
	docname?: string;
	/** The file itself, of one that is uploaded when its message is sent. */
	blob?: File;
}

export interface LastMessage {
	name?: string;
	content: string;
	senderId: string;
	createdAt?: string;
	seen?: boolean;
	new?: boolean;
}

/** The message a message answers. */
export interface ReplyMessage {
	_id: string;
	content: string;
	senderId: string;
	username?: string;
	createdAt?: string;
}

/** A conversation: the Communications with one address or number. */
export interface Room {
	roomId: string;
	roomName: string;
	avatar: string;
	users: RoomUser[];
	unreadCount?: number;
	lastMessage?: LastMessage;
	communicationMedium?: CommunicationMedium;
	contactName?: string | null;
	phoneNo?: string | null;
	emailId?: string | null;
	referenceDoctype?: string | null;
	referenceName?: string | null;
}

/** An address or number of a contact, to start a conversation with. */
export interface Recipient {
	roomId: string;
	medium: "Email" | "SMS";
	address: string;
	name: string;
}

/** One message: a Communication. */
export interface Message {
	_id: string;
	senderId: string;
	content?: string;
	username?: string;
	avatar?: string;
	date?: string;
	timestamp?: string;
	createdAt?: string;
	distributed?: boolean;
	seen?: boolean;
	failure?: boolean;
	files?: MessageFile[];
	replyMessage?: ReplyMessage;
	communicationName?: string;
	communicationMedium?: CommunicationMedium;
	sentOrReceived?: SentOrReceived;
	subject?: string | null;
	referenceDoctype?: string | null;
	referenceName?: string | null;
	/** Of a message that is only on this device so far: still to be sent, or refused. */
	queued?: "waiting" | "failed";
	/** Why the server refused it. */
	error?: string;
}

export interface CurrentUser {
	_id: string;
	username: string;
	avatar: string;
	email: string;
	fullName: string;
	status: UserStatus;
}

export interface RoomsResponse {
	rooms: Room[];
	total: number;
	page: number;
	hasMore: boolean;
}

export interface MessagesResponse {
	messages: Message[];
	total: number;
	page: number;
	hasMore: boolean;
}

export interface SendMessageResponse {
	success: boolean;
	message: Message | null;
	error: string | null;
}

export interface MarkSeenResponse {
	success: boolean;
	count: number;
}

/** What an action on a room or a message returns. */
export interface ActionResponse {
	success: boolean;
	count: number;
	error: string | null;
}

/** What the reply box emits. */
export interface SendMessageEvent {
	roomId: string;
	content: string;
	files?: MessageFile[];
	replyMessage?: ReplyMessage;
	/** Of an e-mail; the server makes one when it is empty. */
	subject?: string;
}

/** The new_communication payload notify_new_communication (api/chat/api.py) publishes. */
export interface NewCommunication {
	phone_no?: string;
	sender?: string;
	recipients?: string;
	communication_medium?: string;
	sent_or_received?: string;
}

/** An e-mail to go on writing in the desk's dialog. */
export interface EmailDraft {
	recipients: string;
	subject: string;
	content: string;
	files: MessageFile[];
	/** The Communication it answers. */
	answers?: string;
}

/** What the reply box hands over when its e-mail moves to the desk's dialog. */
export interface PopOutEvent {
	subject: string;
	/** Whether the subject is one the user wrote, which starts a new e-mail thread. */
	newSubject: boolean;
	content: string;
	files: MessageFile[];
}
