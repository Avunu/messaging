// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** What the app's own components show: notices, questions, the contact form and the connection. */

import { ref, shallowRef } from "vue";
import type { Tone } from "../chat/host.ts";
import type { Room } from "../chat/types.ts";

export interface Notice {
	id: number;
	text: string;
	tone: Tone;
}

const NOTICE_TIME = 5000;

export const notices = ref<Notice[]>([]);
let lastNotice = 0;

/** Shows a text for a moment. Frappe's messages can hold HTML, of which the text is shown. */
export function notify(message: string, tone: Tone): void {
	const text = new DOMParser().parseFromString(message, "text/html").body.textContent ?? "";
	if (notices.value.some((one) => one.text === text)) return;
	const id = ++lastNotice;
	notices.value.push({ id, text, tone });
	setTimeout(() => (notices.value = notices.value.filter((one) => one.id !== id)), NOTICE_TIME);
}

export interface Question {
	text: string;
	answer: (yes: boolean) => void;
}
export const question = shallowRef<Question | null>(null);

export const ask = (text: string): Promise<boolean> =>
	new Promise((resolve) => {
		question.value?.answer(false);
		question.value = { text, answer: resolve };
	});

export interface NewContact {
	room: Room;
	created: (name: string) => void;
}
export const newContact = shallowRef<NewContact | null>(null);

/** Whether the server could be reached when it was last tried. */
export const online = ref(navigator.onLine);
