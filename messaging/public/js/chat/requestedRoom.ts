// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** What the chat is asked to show from outside its own components. */

import { ref } from "vue";

/** The conversation a notification asks for: ChatView opens it, then clears this. */
export const requestedRoom = ref<string | null>(null);

/** Whether the chat asks who a new message goes to. The page's menu opens that too. */
export const composing = ref(false);

/** Takes the room out of `/desk/communication/view/chat#room=…`, the URL of a notification. */
export function takeRoomFromUrl(): void {
	const room = new URLSearchParams(window.location.hash.slice(1)).get("room");
	if (!room) return;
	requestedRoom.value = room;
	// So that a reload, or a copy of the URL, does not open it again.
	history.replaceState(history.state, "", window.location.pathname + window.location.search);
}
