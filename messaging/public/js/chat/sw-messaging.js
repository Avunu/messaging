// Copyright (c) 2025, Avunu LLC
// License: MIT. See license.txt

/**
 * Service Worker for Messaging push notifications.
 *
 * Shows a notification for each push message, and opens its conversation on a click. It controls
 * no page: its scope is the folder it is served from, and receiving push messages needs no more.
 */

/* eslint-env serviceworker */
/* global clients */

const CHAT_URL = "/desk/communication/view/chat";
/** How long a tab may take to say that it opens the conversation, in milliseconds. */
const ANSWER_TIME = 500;

self.addEventListener("push", (event) => {
	if (!event.data) return;

	let payload;
	try {
		payload = event.data.json();
	} catch {
		payload = { body: event.data.text() };
	}

	event.waitUntil(
		self.registration.showNotification(payload.title || "New Message", {
			body: payload.body || "",
			icon: payload.icon || "/assets/messaging/images/message-icon.png",
			badge: payload.badge || "/assets/messaging/images/badge-icon.png",
			tag: payload.tag || "messaging-chat-general",
			renotify: true,
			data: { room_id: payload.room_id || "", url: payload.url || CHAT_URL },
			actions: [
				{ action: "open", title: "Open" },
				{ action: "dismiss", title: "Dismiss" },
			],
		}),
	);
});

/** Asks a tab to open a conversation. False when it does not answer, as a page without the chat. */
function askToOpen(client, room_id) {
	return new Promise((resolve) => {
		const channel = new MessageChannel();
		channel.port1.addEventListener("message", () => resolve(true));
		channel.port1.start();
		setTimeout(() => resolve(false), ANSWER_TIME);
		client.postMessage({ type: "MESSAGING_OPEN_ROOM", room_id }, [channel.port2]);
	});
}

async function openRoom({ room_id, url }) {
	const tabs = await clients.matchAll({ type: "window", includeUncontrolled: true });
	const desk = tabs
		.filter((tab) => new URL(tab.url).pathname.startsWith("/desk"))
		.toSorted((a, b) => Number(b.visibilityState === "visible") - Number(a.visibilityState === "visible"));

	for (const tab of desk) {
		// One after the other: the first that answers opens the conversation, and no other does.
		// oxlint-disable-next-line no-await-in-loop
		if (await askToOpen(tab, room_id)) return tab.focus();
	}
	return clients.openWindow(url);
}

self.addEventListener("notificationclick", (event) => {
	event.notification.close();
	if (event.action === "dismiss") return;
	event.waitUntil(openRoom(event.notification.data));
});

/**
 * The browser replaced the subscription. The new one reaches the server from the page, which has
 * the CSRF token that needs: see syncSubscription in pushNotifications.ts.
 */
self.addEventListener("pushsubscriptionchange", (event) => {
	const options = event.oldSubscription?.options;
	if (options && !event.newSubscription) {
		event.waitUntil(self.registration.pushManager.subscribe(options));
	}
});
