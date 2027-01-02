// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** What the chat is asked to show from outside its own components. */

import { ref } from "vue";

/** The conversation a notification asks for: ChatView opens it, then clears this. */
export const requestedRoom = ref<string | null>(null);

/** Whether the chat asks who a new message goes to. The page's menu opens that too. */
export const composing = ref(false);

/** Takes what the URL asks for: `#room=…` in a notification's, `#compose` in the app's shortcut. */
export function takeRoomFromUrl(): void {
	const asked = new URLSearchParams(window.location.hash.slice(1));
	const room = asked.get("room");
	if (!room && !asked.has("compose")) return;
	if (room) requestedRoom.value = room;
	else composing.value = true;
	// So that a reload, or a copy of the URL, does not open it again.
	history.replaceState(history.state, "", window.location.pathname + window.location.search);
}
