// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * Maps the chat endpoints' rooms and messages to @advanced-chat/components' models.
 *
 * The one place that knows both, so a change in the component's data model stays here.
 */

import type { ChatModel, MessageModel, MessageStatus, MessageSummary, User } from "@advanced-chat/components";
import type { Message, ReplyMessage, Room, RoomUser } from "./types.ts";

const user = (id: string, name?: string, avatar?: string): User => ({
	id,
	name: name || id,
	avatar,
	status: { state: "offline" },
});

/**
 * The component shows a user's `lastActiveAt` under the conversation's name, as it is when it does
 * not parse as a date. That line says how the person is reached. The parentheses keep a number
 * from parsing: `new Date("SMS: 72345")` is a date, `new Date("SMS (72345)")` is not.
 */
const roomUser = (from: RoomUser, reachedBy: string): User => ({
	id: from._id,
	name: from.username || from._id,
	avatar: from.avatar,
	status: { state: from.status.state, lastActiveAt: reachedBy },
});

export function toChat(room: Room): ChatModel {
	const address = room.roomId.slice(room.roomId.indexOf(":") + 1);
	const reachedBy = `${__(room.communicationMedium ?? "Email")} (${address})`;
	const last = room.lastMessage;

	return {
		id: room.roomId,
		name: room.roomName,
		avatar: room.avatar,
		unreadCount: room.unreadCount,
		users: room.users.map((from) => roomUser(from, reachedBy)),
		lastMessage: last && {
			id: last.name || room.roomId,
			sender: user(last.senderId),
			content: last.content,
			createdAt: last.createdAt ?? "",
		},
	};
}

function status(message: Message): MessageStatus {
	if (message.queued) return message.queued === "failed" ? "failed" : "sending";
	if (message.failure) return "failed";
	return message.distributed ? "delivered" : "sent";
}

const toReply = (reply: ReplyMessage): MessageSummary => ({
	id: reply._id,
	sender: user(reply.senderId, reply.username),
	content: reply.content,
	createdAt: reply.createdAt ?? "",
});

/**
 * @param currentUserId The component puts the messages of this sender on the right. Every sent
 * message belongs there, whichever colleague sent it, so each takes this id and keeps its name.
 */
export function toMessage(message: Message, currentUserId: string): MessageModel {
	const sent = message.sentOrReceived === "Sent";
	return {
		id: message._id,
		sender: user(sent ? currentUserId : message.senderId, message.username, message.avatar),
		content: message.content ?? "",
		createdAt: message.createdAt ?? "",
		status: sent ? status(message) : undefined,
		files: message.files,
		disableReactions: true,
		reply: message.replyMessage && toReply(message.replyMessage),
	};
}

/** Plain text of a message, for a preview or the clipboard. Parsing this way runs no script. */
export function plainText(html: string): string {
	return new DOMParser().parseFromString(html, "text/html").body.textContent ?? "";
}
