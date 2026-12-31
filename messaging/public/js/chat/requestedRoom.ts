// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The conversation a notification asks the chat to open: ChatView opens it, then clears this. */

import { ref } from "vue";

export const requestedRoom = ref<string | null>(null);

/** Takes the room out of `/desk/communication/view/chat#room=…`, the URL of a notification. */
export function takeRoomFromUrl(): void {
	const room = new URLSearchParams(window.location.hash.slice(1)).get("room");
	if (!room) return;
	requestedRoom.value = room;
	// So that a reload, or a copy of the URL, does not open it again.
	history.replaceState(history.state, "", window.location.pathname + window.location.search);
}
