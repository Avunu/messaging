// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The chat's host in the standalone app: calls that fall back on the device, and the outbox. */

import { io, type Socket } from "socket.io-client";
import type { ChatEvents, Host } from "../chat/host.ts";
import { channelLabel, totalUnread } from "../chat/channels.ts";
import type {
	CommunicationMedium,
	Message,
	MessageFile,
	NewCommunication,
	Room,
	RoomsResponse,
	SendMessageEvent,
} from "../chat/types.ts";
import { fileExtension } from "../chat/upload.ts";
import { boot } from "./boot.ts";
import * as db from "./db.ts";
import { keep, outdated, recall, recallExact } from "./kept.ts";
import { announce, flush, onNews, SYNC_TAG, waiting } from "./outbox.ts";
import { getSession, post, ServerError, UnreachableError } from "./server.ts";
import { ask, newContact, notify, online } from "./state.ts";

const API = "messaging.messaging.api.chat.api.";
/** How often waiting messages are tried again while the app is open, in milliseconds. */
const RETRY_TIME = 30_000;

let csrfToken = boot.csrf_token;

/** To the login page, which comes back here. */
export function signIn(): void {
	window.location.href = `/login?${new URLSearchParams({ "redirect-to": "/messaging" })}`;
}

/** Brings the token up to date, or the page when someone else has signed in meanwhile. */
async function renewSession(): Promise<void> {
	const session = await getSession();
	if (!session) signIn();
	else if (session.user !== boot.user) window.location.reload();
	else csrfToken = session.csrf_token;
}

async function callServer<T>(method: string, args: Record<string, unknown>): Promise<T> {
	try {
		return await post<T>(method, args, csrfToken);
	} catch (error) {
		if (!(error instanceof ServerError) || ![400, 401, 403].includes(error.status)) throw error;
		const before = csrfToken;
		await renewSession();
		// The kept page, or one open since before a new login, had an old token.
		if (csrfToken === before) throw error;
		return post<T>(method, args, csrfToken);
	}
}

const doesNotChange = (method: string): boolean => /\.(get|search)_\w+$/.test(method);

async function call<T>(
	method: string,
	args: Record<string, unknown> = {},
	options: { quiet?: boolean } = {},
): Promise<T> {
	try {
		const answer = await callServer<T>(method, args);
		online.value = true;
		await keep(boot.user, method, args, answer);
		if (method === `${API}get_rooms` && args.page === 1) keepMessages((answer as RoomsResponse).rooms);
		return answer;
	} catch (error) {
		if (error instanceof UnreachableError) {
			online.value = false;
			const kept = doesNotChange(method) ? await recall<T>(boot.user, method, args) : undefined;
			if (kept !== undefined) return kept;
		}
		if (!options.quiet) {
			const message =
				error instanceof UnreachableError
					? __("You are offline. Try again once you are connected.")
					: (error as Error).message;
			notify(message || __("That did not work"), "error");
		}
		throw error;
	}
}

// ---------------------------------------------------------------------------
// Conversations for offline use
// ---------------------------------------------------------------------------

let keeping = false;

/** Fetches the messages of the listed conversations that changed, so that they open offline. */
async function keepMessages(rooms: Room[]): Promise<void> {
	if (keeping) return;
	keeping = true;
	try {
		for (const { roomId } of await outdated(boot.user, rooms)) {
			const args = { room_id: roomId, page: 1, limit: 50, before_id: "" };
			const method = `${API}get_messages`;
			// One at a time, to leave the connection to what the user does.
			// oxlint-disable-next-line no-await-in-loop
			await keep(boot.user, method, args, await callServer(method, args));
		}
	} catch (error) {
		console.warn("[Messaging] Not every conversation is kept for offline use:", error);
	} finally {
		keeping = false;
	}
}

// ---------------------------------------------------------------------------
// The outbox
// ---------------------------------------------------------------------------

type SyncRegistration = ServiceWorkerRegistration & {
	sync?: { register: (tag: string) => Promise<void> };
};

/** Asks the browser to send the messages later, if the app is closed before they are. */
async function sendLater(): Promise<void> {
	try {
		const registration = (await navigator.serviceWorker?.getRegistration("/messaging")) as
			| SyncRegistration
			| undefined;
		await registration?.sync?.register(SYNC_TAG);
	} catch {
		// Not every browser allows it. They are sent the next time the app opens.
	}
}

/** Sends what waits, now. */
export async function sendWaiting(): Promise<void> {
	try {
		const { state } = await flush();
		if (state === "signed-out") signIn();
		else if (state === "done") online.value = true;
	} catch (error) {
		if (error instanceof UnreachableError) online.value = false;
		else console.error("[Messaging] Waiting messages could not be sent:", error);
		await sendLater();
	}
}

/** How a message looks until the server has it. */
const lines = (html: string): string => {
	const spaced = html.replace(/<br\s*\/?>/gi, "\n").replace(/<\/(p|li|blockquote)>/gi, "\n</$1>");
	return (new DOMParser().parseFromString(spaced, "text/html").body.textContent ?? "").trim();
};

/** The addresses of files on the device, for as long as their message waits. */
const previews = new Map<string, string>();

function previewUrl(key: string, blob: Blob): string {
	let url = previews.get(key);
	if (!url) previews.set(key, (url = URL.createObjectURL(blob)));
	return url;
}

function dropPreviews(id: string): void {
	for (const [key, url] of previews) {
		if (!key.startsWith(`${id}/`)) continue;
		URL.revokeObjectURL(url);
		previews.delete(key);
	}
}

function toMessage(item: db.Queued): Message {
	const text = lines(item.content);
	return {
		_id: item.id,
		senderId: item.user,
		username: boot.full_name,
		content: item.subject ? `**${item.subject}**\n\n${text}` : text,
		createdAt: item.createdAt,
		sentOrReceived: "Sent",
		subject: item.subject,
		replyMessage: item.reply,
		files: item.files.map(({ name, type, extension, size, url, blob }, index) => ({
			name,
			type,
			extension,
			size,
			url: blob ? previewUrl(`${item.id}/${index}`, blob) : url,
		})),
		queued: item.error ? "failed" : "waiting",
		error: item.error && __(item.error),
	};
}

/** Changes the outbox, tells every open page of the app, this one included, and sends. */
async function change(action: Promise<void>, sendNow = true): Promise<void> {
	await action;
	announce({});
	if (sendNow) void sendWaiting();
}

const outbox: Host["outbox"] = {
	add: (event: SendMessageEvent) =>
		change(
			db.put("outbox", {
				id: crypto.randomUUID(),
				user: boot.user,
				roomId: event.roomId,
				content: event.content,
				subject: event.subject,
				// Plain copies: what Vue watches cannot be stored.
				reply: event.replyMessage && { ...event.replyMessage },
				files: (event.files ?? []).map((file) => Object.assign({}, file)),
				createdAt: new Date().toISOString(),
			}),
		),
	waiting: async (roomId) =>
		(await waiting(boot.user)).filter((item) => item.roomId === roomId).map(toMessage),
	retry: async (id) => {
		const item = await db.get("outbox", id);
		if (item) await change(db.put("outbox", { ...item, error: undefined }));
	},
	discard: async (id) => {
		await change(db.remove("outbox", id), false);
		dropPreviews(id);
	},
};

export const waitingCount = async (): Promise<number> => (await waiting(boot.user)).length;

/**
 * Takes the kept conversations and this user's waiting messages off the device. Another user's
 * messages stay: they are on no server yet, and go out once that user signs in again.
 */
export async function forget(): Promise<void> {
	const own = await waiting(boot.user);
	await Promise.all([db.clear("kept"), ...own.map(({ id }) => db.remove("outbox", id))]);
}

// ---------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------

/** Whether the server answers, whoever is signed in. */
const isReachable = (): Promise<boolean> =>
	getSession().then(
		() => true,
		(error) => !(error instanceof UnreachableError),
	);

let socket: Socket | undefined;

/** The site's socket, as frappe's own client connects to it (socketio_client.js). */
function connect(): Socket {
	if (socket) return socket;
	const { protocol, hostname, origin } = window.location;
	const host = boot.dev_server ? `${protocol}//${hostname}:${boot.socketio_port}` : origin;
	socket = io(`${host}/${boot.sitename}`, { withCredentials: true });
	// On each connection: the server forgets the rooms of a socket that was gone.
	socket.on("connect", () => socket?.emit("doctype_subscribe", "Communication"));
	return socket;
}

function listen({ newCommunication, resumed, queueChanged }: ChatEvents): () => void {
	const live = connect();
	const onMessage = (comm: NewCommunication): void => newCommunication(comm);
	live.on("new_communication", onMessage);

	const resume = async (): Promise<void> => {
		if (document.visibilityState === "hidden") return;
		if (!live.connected) live.connect();
		void sendWaiting();
		// Asked first: each call the chat makes in vain tells the user again that they are offline.
		if (!online.value) online.value = await isReachable();
		if (online.value) resumed?.();
	};
	const onOffline = (): void => void (online.value = false);
	const onSent = onNews(({ sent }) => queueChanged?.(sent));
	const retry = setInterval(async () => {
		const some = (await waiting(boot.user)).some(({ error }) => !error);
		if (!online.value) void resume();
		else if (some) void sendWaiting();
	}, RETRY_TIME);

	window.addEventListener("online", resume);
	window.addEventListener("offline", onOffline);
	document.addEventListener("visibilitychange", resume);
	void sendWaiting();

	return () => {
		live.off("new_communication", onMessage);
		clearInterval(retry);
		onSent();
		window.removeEventListener("online", resume);
		window.removeEventListener("offline", onOffline);
		document.removeEventListener("visibilitychange", resume);
	};
}

// ---------------------------------------------------------------------------

const slug = (doctype: string): string => doctype.toLowerCase().replaceAll(" ", "-");

async function showUnread(counts: Partial<Record<CommunicationMedium, number>>): Promise<void> {
	try {
		await navigator.setAppBadge?.(totalUnread(counts));
	} catch {
		// Not allowed in a browser the app is not installed from.
	}
}

export const portalHost: Host = {
	user: boot.user,
	standalone: true,
	permissions: boot.permissions,
	call,
	recall: (method, args) => recallExact(boot.user, method, args),
	takeFile: (file): Promise<MessageFile> =>
		Promise.resolve({
			name: file.name,
			type: file.type,
			extension: fileExtension(file.name),
			url: "",
			size: file.size,
			blob: file,
		}),
	notify,
	confirm: ask,
	copy: (text) => {
		navigator.clipboard.writeText(text).then(
			() => notify(__("Copied"), "success"),
			() => notify(__("This browser did not allow copying"), "error"),
		);
	},
	listen,
	showChat: () => {},
	openDocument: (doctype, name) =>
		void window.open(`/desk/${slug(doctype)}/${encodeURIComponent(name)}`, "_blank", "noopener"),
	createContact: (room, created) => {
		newContact.value = { room, created };
		return Promise.resolve();
	},
	outbox,
	unreadChanged: (counts) => void showUnread(counts),
};

/** How a conversation's person is reached, for the contact form. */
export const addressLabel = (room: Room): string => channelLabel(room.communicationMedium ?? "Email");
