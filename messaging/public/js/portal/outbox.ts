// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * Sends the messages that wait on the device.
 *
 * The page does this, and so does the service worker once the device is back online with the page
 * closed. A lock keeps the two from doing it at once, and the message's ID keeps the server from
 * sending one twice when its answer got lost.
 */

import type { Message, MessageFile, SendMessageResponse } from "../chat/types.ts";
import { toMessageFile, uploadForm, type UploadedFile } from "../chat/upload.ts";
import * as db from "./db.ts";
import { getSession, post, ServerError, type Session } from "./server.ts";

export const SYNC_TAG = "messaging-outbox";

/** What changed, told to every page of the app that is open. */
export interface OutboxNews {
	sent?: db.SentEvent;
}

const CHANNEL = "messaging-outbox";

/** A channel for each announcement: the worker does not live long enough to keep one. */
export function announce(news: OutboxNews): void {
	const channel = new BroadcastChannel(CHANNEL);
	channel.postMessage(news);
	channel.close();
}

export function onNews(listener: (news: OutboxNews) => void): () => void {
	const channel = new BroadcastChannel(CHANNEL);
	channel.addEventListener("message", (event: MessageEvent<OutboxNews>) => listener(event.data));
	return () => channel.close();
}

/** The messages of a user still to be sent, oldest first. */
export async function waiting(user: string): Promise<db.Queued[]> {
	const queued = await db.all("outbox");
	return queued.filter((one) => one.user === user).toSorted((a, b) => a.createdAt.localeCompare(b.createdAt));
}

/** Uploads what is not yet, noting each, so that a lost connection does not start all over. */
async function upload(item: db.Queued, { csrf_token }: Session): Promise<MessageFile[]> {
	for (const [index, file] of item.files.entries()) {
		if (!file.blob) continue;
		const { blob, name } = file;
		// One after the other: frappe would write two files of the same name into one.
		// oxlint-disable-next-line no-await-in-loop
		const uploaded = await post<UploadedFile>("upload_file", uploadForm(blob, name), csrf_token);
		item.files[index] = toMessageFile(uploaded, blob, name);
		// oxlint-disable-next-line no-await-in-loop
		await db.put("outbox", item);
	}
	return item.files;
}

async function send(item: db.Queued, session: Session): Promise<Message> {
	const files = await upload(item, session);
	const response = await post<SendMessageResponse>(
		"messaging.messaging.api.chat.api.send_message",
		{
			room_id: item.roomId,
			content: item.content,
			files,
			reply_message_id: item.reply?._id ?? "",
			subject: item.subject ?? "",
			client_id: item.id,
		},
		session.csrf_token,
	);
	if (!response.success || !response.message) throw new ServerError(response.error ?? "", 200, "");
	return response.message;
}

export type Flushed = "nothing" | "done" | "signed-out";

/**
 * Sends what waits. Rejects with an UnreachableError when the server cannot be reached, which
 * leaves the rest waiting.
 *
 * @returns The messages the server refused just now, or that nobody is signed in.
 */
export async function flush(): Promise<{ state: Flushed; refused: db.Queued[] }> {
	return navigator.locks.request("messaging-outbox", async () => {
		const refused: db.Queued[] = [];
		const queue = (await db.all("outbox")).filter(({ error }) => !error);
		if (!queue.length) return { state: "nothing" as const, refused };

		const session = await getSession();
		if (!session) return { state: "signed-out" as const, refused };

		for (const { id } of await waiting(session.user)) {
			// Read again: it may have been discarded while the one before it was sent.
			// oxlint-disable-next-line no-await-in-loop
			const item = await db.get("outbox", id);
			if (!item || item.error) continue;
			try {
				// In order, as they were written.
				// oxlint-disable-next-line no-await-in-loop
				const message = await send(item, session);
				// oxlint-disable-next-line no-await-in-loop
				await db.remove("outbox", id);
				announce({ sent: { roomId: item.roomId, message } });
			} catch (error) {
				if (!(error instanceof ServerError)) throw error;
				item.error = error.message || "Failed to send message";
				refused.push(item);
				// oxlint-disable-next-line no-await-in-loop
				await db.put("outbox", item);
				announce({});
			}
		}
		return { state: "done" as const, refused };
	});
}
