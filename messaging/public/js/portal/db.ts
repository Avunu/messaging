// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** What the app keeps on the device, in IndexedDB. The page and the service worker share it. */

import type { Message, MessageFile, ReplyMessage } from "../chat/types.ts";

/** What a call answered last. */
export interface Kept {
	/** The user it was for, and the call: see keyOf in kept.ts. */
	key: string;
	user: string;
	value: unknown;
	savedAt: number;
}

/** A message to send. */
export interface Queued {
	/** The server sends a message of this ID once, however often it is asked to. */
	id: string;
	user: string;
	roomId: string;
	content: string;
	subject?: string;
	reply?: ReplyMessage;
	files: MessageFile[];
	createdAt: string;
	/** Set when the server refused it, which trying again does not change by itself. */
	error?: string;
}

export interface SentEvent {
	roomId: string;
	message: Message;
}

interface Stores {
	kept: Kept;
	outbox: Queued;
}

const NAME = "messaging";
const VERSION = 1;

const done = <T>(request: IDBRequest<T>): Promise<T> =>
	new Promise((resolve, reject) => {
		request.addEventListener("success", () => resolve(request.result));
		request.addEventListener("error", () => reject(request.error ?? new Error("IndexedDB failed")));
	});

let opening: Promise<IDBDatabase> | undefined;

function open(): Promise<IDBDatabase> {
	opening ??= (async () => {
		const request = indexedDB.open(NAME, VERSION);
		request.addEventListener("upgradeneeded", () => {
			request.result.createObjectStore("kept", { keyPath: "key" });
			request.result.createObjectStore("outbox", { keyPath: "id" });
		});
		const db = await done(request);
		const forget = (): void => void (opening = undefined);
		db.addEventListener("close", forget);
		db.addEventListener("versionchange", () => {
			db.close();
			forget();
		});
		return db;
	})();
	opening.catch(() => (opening = undefined));
	return opening;
}

async function store(name: keyof Stores, mode: IDBTransactionMode): Promise<IDBObjectStore> {
	return (await open()).transaction(name, mode).objectStore(name);
}

export const get = async <N extends keyof Stores>(name: N, key: string): Promise<Stores[N] | undefined> =>
	done((await store(name, "readonly")).get(key));

export const all = async <N extends keyof Stores>(name: N): Promise<Stores[N][]> =>
	done((await store(name, "readonly")).getAll());

export async function put<N extends keyof Stores>(name: N, value: Stores[N]): Promise<void> {
	await done((await store(name, "readwrite")).put(value));
}

export async function remove(name: keyof Stores, key: string): Promise<void> {
	await done((await store(name, "readwrite")).delete(key));
}

export async function clear(name: keyof Stores): Promise<void> {
	await done((await store(name, "readwrite")).clear());
}
