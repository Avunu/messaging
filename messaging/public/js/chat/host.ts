// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * What the chat needs from the page it is in.
 *
 * The same components run in two places: as a view of the desk (desk.ts) and in the standalone app
 * at /messaging (../portal/host.ts). Whatever differs between them goes through here, so nothing
 * else in this folder names `frappe`, and a change to the chat reaches both.
 */

import type { ChatPermissions } from "./actions.ts";
import type {
	CommunicationMedium,
	EmailDraft,
	Message,
	MessageFile,
	NewCommunication,
	Room,
	SendMessageEvent,
} from "./types.ts";

export type Tone = "success" | "error" | "warning" | "info";

/** What the page tells the chat about. */
export interface ChatEvents {
	newCommunication: (comm: NewCommunication) => void;
	/** The page is back online, or on screen again: what is shown may be out of date. */
	resumed?: () => void;
	/** A waiting message changed: `sent` names the message it became, if it did. */
	queueChanged?: (sent?: { roomId: string; message: Message }) => void;
}

/** Messages that wait on the device until they can be sent. */
export interface Outbox {
	/** Keeps a message and starts sending it. Rejects when the device cannot keep it. */
	add: (event: SendMessageEvent) => Promise<void>;
	/** The messages of a conversation still to be sent, oldest first. */
	waiting: (roomId: string) => Promise<Message[]>;
	retry: (id: string) => Promise<void>;
	discard: (id: string) => Promise<void>;
}

export interface Host {
	/** The session user's ID. */
	readonly user: string;
	/** Whether the chat is a page of its own, with its own navigation on a narrow screen. */
	readonly standalone: boolean;
	readonly permissions: ChatPermissions;
	/** Calls a server method. When it fails the user has been told why, unless it is `quiet`. */
	call: <T>(method: string, args?: Record<string, unknown>, options?: { quiet?: boolean }) => Promise<T>;
	/** What a call answered last, if the device keeps that, to show until the server answers. */
	recall: <T>(method: string, args: Record<string, unknown>) => Promise<T | undefined>;
	/** Takes a chosen file: uploads it, or keeps it until its message is sent. */
	takeFile: (file: File) => Promise<MessageFile>;
	notify: (message: string, tone: Tone) => void;
	confirm: (question: string) => Promise<boolean>;
	copy: (text: string) => void;
	/** Starts telling the chat about events, until the function it returns is called. */
	listen: (events: ChatEvents) => () => void;
	/** Brings the chat on screen, from wherever the user is. */
	showChat: () => void;
	openDocument: (doctype: string, name: string) => void;
	/** Shows a document beside the chat, where the page can. */
	previewDocument?: (doctype: string, name: string) => Promise<void>;
	createContact: (room: Room, created: (name: string) => void) => Promise<void>;
	/** Continues an e-mail in a fuller editor, where the page has one. Resolves to whether it opened. */
	openEmailDialog?: (draft: EmailDraft) => Promise<boolean>;
	readonly outbox?: Outbox;
	unreadChanged?: (counts: Partial<Record<CommunicationMedium, number>>) => void;
}

let current: Host | undefined;

/** Each page calls this once, before it shows the chat. */
export function setHost(page: Host): void {
	current = page;
}

export function host(): Host {
	if (!current) throw new Error("The chat has no host: call setHost first");
	return current;
}
