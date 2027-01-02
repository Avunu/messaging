// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * What the page hands to the app (messaging/portal.py), and the translations out of it.
 *
 * main.ts imports this before the chat, whose modules translate their labels as they load.
 */

import type { ChatPermissions } from "../chat/actions.ts";

export interface Boot {
	user: string;
	full_name: string;
	theme: "Light" | "Dark" | "Automatic";
	csrf_token: string;
	sitename: string;
	socketio_port: number;
	dev_server: boolean;
	lang: string;
	messages: Record<string, string>;
	permissions: ChatPermissions;
	assets: string[];
}

declare global {
	interface Window {
		messaging_boot?: Boot;
	}
}

/** Puts values in place of `{0}`, `{1}` and so on, as the desk's `__` does. */
export const fill = (text: string, values: readonly unknown[] = []): string =>
	text.replace(/\{(\d+)\}/g, (match, index) => String(values[Number(index)] ?? match));

if (!window.messaging_boot) throw new Error("The page has no boot data");
export const boot: Boot = window.messaging_boot;

const translate = (text: string, values?: readonly unknown[] | null, context?: string | null): string =>
	fill((context && boot.messages[`${text}:${context}`]) || boot.messages[text] || text, values ?? []);

Object.assign(window, { __: translate });
