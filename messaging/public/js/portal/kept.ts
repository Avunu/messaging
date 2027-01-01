// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The conversations the app keeps on the device, to show before the server answers and offline. */

import type { MessagesResponse, Room, RoomsResponse } from "../chat/types.ts";
import * as db from "./db.ts";

const API = "messaging.messaging.api.chat.api.";
/** The conversations and lists kept; the ones used longest ago go first. */
const MOST = 200;

type Args = Record<string, unknown>;

/** What a call is kept under, or null for one that is not kept. */
function keyOf(user: string, method: string, args: Args): string | null {
	const name = method.startsWith(API) ? method.slice(API.length) : "";
	switch (name) {
		case "get_current_user":
		case "get_unread_counts":
			return `${user}|${name}`;
		case "get_rooms":
			return args.page === 1 && !args.search
				? `${user}|${name}|${String(args.folder)}|${String(args.medium)}|${String(args.unread)}`
				: null;
		case "get_messages":
			return args.page === 1 ? `${user}|${name}|${String(args.room_id)}` : null;
		default:
			return null;
	}
}

/** A room for an address there is none kept for, so that a first message can be written offline. */
function newRoom(roomId: string): Room | undefined {
	const at = roomId.indexOf(":");
	const medium = roomId.slice(0, at);
	let address = roomId.slice(at + 1);
	if (medium === "SMS") {
		// Only a number with its country code is certain to be the one that is meant.
		if (!address.trim().startsWith("+")) return undefined;
		address = `+${address.replace(/\D/g, "")}`;
	} else if (medium !== "Email") return undefined;
	return {
		roomId: `${medium}:${address}`,
		roomName: address,
		avatar: "/assets/frappe/images/default-avatar.png",
		users: [],
		unreadCount: 0,
		communicationMedium: medium,
		...(medium === "SMS" ? { phoneNo: address } : { emailId: address }),
	};
}

/** The rooms of every list that is kept, newest first. */
async function everyRoom(user: string): Promise<Room[]> {
	const lists = (await db.all("kept")).filter(({ key }) => key.startsWith(`${user}|get_rooms|`));
	const rooms = new Map<string, Room>();
	for (const { value } of lists.toSorted((a, b) => b.savedAt - a.savedAt)) {
		for (const room of (value as RoomsResponse).rooms) {
			if (!rooms.has(room.roomId)) rooms.set(room.roomId, room);
		}
	}
	return [...rooms.values()];
}

const matches = (room: Room, search: string): boolean => {
	const text = `${room.roomName} ${room.roomId} ${room.lastMessage?.content ?? ""}`.toLowerCase();
	return search
		.toLowerCase()
		.split(/\s+/)
		.every((word) => text.includes(word));
};

/** A list that is not kept itself, out of the whole folder's list, which is. */
async function narrowed(user: string, method: string, args: Args): Promise<RoomsResponse | undefined> {
	if (args.page !== 1) return undefined;
	const whole = keyOf(user, method, { ...args, search: "", medium: "All", unread: 0 }) ?? "";
	const list = (await db.get("kept", whole))?.value as RoomsResponse | undefined;
	const rooms = list?.rooms.filter(
		(room) =>
			(args.medium === "All" || room.communicationMedium === args.medium) &&
			(!args.unread || room.unreadCount) &&
			matches(room, String(args.search ?? "")),
	);
	return rooms && { rooms, total: rooms.length, page: 1, hasMore: false };
}

/** What a call answered last, for as long as the device keeps that. */
export async function recall<T>(user: string, method: string, args: Args): Promise<T | undefined> {
	try {
		const key = keyOf(user, method, args);
		const kept = key ? await db.get("kept", key) : undefined;
		if (kept) return kept.value as T;
		if (method === `${API}get_rooms`) return (await narrowed(user, method, args)) as T | undefined;
		if (method === `${API}get_room`) {
			const id = String(args.room_id);
			const known = (await everyRoom(user)).find((room) => room.roomId === id);
			return (known ?? newRoom(id)) as T | undefined;
		}
		if (method === `${API}get_messages` && args.page === 1) {
			const room = (await everyRoom(user)).find(({ roomId }) => roomId === args.room_id);
			// It has messages that are not on this device, which is not the same as having none.
			if (room?.lastMessage) return undefined;
			return { messages: [], total: 0, page: 1, hasMore: false } as T;
		}
	} catch (error) {
		// Without its storage, as in some private windows, the app works online only.
		console.error("[Messaging] Nothing could be read from this device:", error);
	}
	return undefined;
}

/** Like recall, but only what was really kept: for showing something while the server answers. */
export async function recallExact<T>(user: string, method: string, args: Args): Promise<T | undefined> {
	const key = keyOf(user, method, args);
	try {
		return key ? ((await db.get("kept", key))?.value as T | undefined) : undefined;
	} catch {
		return undefined;
	}
}

export async function keep(user: string, method: string, args: Args, value: unknown): Promise<void> {
	const key = keyOf(user, method, args);
	if (!key) return;
	try {
		await db.put("kept", { key, user, value, savedAt: Date.now() });
	} catch (error) {
		console.error("[Messaging] Nothing could be kept on this device:", error);
	}
}

/** Lets go of what another user left here, and of the conversations used longest ago. */
export async function tidy(user: string): Promise<void> {
	try {
		const kept = await db.all("kept");
		const own = kept.filter((one) => one.user === user).toSorted((a, b) => b.savedAt - a.savedAt);
		const stay = new Set(own.slice(0, MOST).map(({ key }) => key));
		await Promise.all(kept.filter(({ key }) => !stay.has(key)).map(({ key }) => db.remove("kept", key)));
	} catch (error) {
		console.error("[Messaging] The device's storage could not be tidied:", error);
	}
}

/** The conversations of a list whose kept messages do not end with the latest one. */
export async function outdated(user: string, rooms: Room[]): Promise<Room[]> {
	const checked = await Promise.all(
		rooms.map(async (room) => {
			const args = { room_id: room.roomId, page: 1 };
			const kept = await recallExact<MessagesResponse>(user, `${API}get_messages`, args);
			return kept?.messages.at(-1)?._id === room.lastMessage?.name ? null : room;
		}),
	);
	return checked.filter((room) => room !== null);
}
