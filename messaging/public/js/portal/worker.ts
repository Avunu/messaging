// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * The chat's service worker, served as /messaging/sw.js (messaging/portal.py).
 *
 * - Shows a notification for each push message, and opens its conversation on a click. The desk
 *   uses it for this too.
 * - Keeps the app's page and its bundles, so that it opens offline.
 * - Sends waiting messages when the device is back online, where the browser has Background Sync.
 */

import * as db from "./db.ts";
import { flush, SYNC_TAG } from "./outbox.ts";

// TypeScript has the worker's own types only in a library that contradicts the page's.
interface ExtendableEvent extends Event {
	waitUntil: (until: Promise<unknown>) => void;
}
interface PushEvent extends ExtendableEvent {
	data: { json: () => unknown; text: () => string } | null;
}
interface ClickEvent extends ExtendableEvent {
	action: string;
	notification: Notification & { data: { room_id: string; url: string } };
}
interface FetchEvent extends ExtendableEvent {
	request: Request;
	respondWith: (response: Promise<Response>) => void;
}
interface WorkerMessageEvent extends ExtendableEvent {
	data: { type?: string; assets?: string[] } | null;
}
interface SubscriptionChangeEvent extends ExtendableEvent {
	oldSubscription?: PushSubscription;
	newSubscription?: PushSubscription;
}
interface WindowClient {
	url: string;
	visibilityState: DocumentVisibilityState;
	focus: () => Promise<WindowClient>;
	postMessage: (message: unknown, transfer: Transferable[]) => void;
}
interface Worker {
	registration: ServiceWorkerRegistration;
	skipWaiting: () => Promise<void>;
	clients: {
		claim: () => Promise<void>;
		matchAll: (options: object) => Promise<WindowClient[]>;
		openWindow: (url: string) => Promise<WindowClient | null>;
	};
	addEventListener: <E extends Event>(type: string, listener: (event: E) => void) => void;
}

const worker = globalThis as unknown as Worker;

const PAGE = "/messaging";
const DESK = "/desk";
const DESK_CHAT = "/desk/communication/view/chat";
const CACHE = "messaging-page";
/** How long a tab may take to say that it opens the conversation, in milliseconds. */
const ANSWER_TIME = 500;
/** How long the server may take for the page before the kept one is shown, in milliseconds. */
const PAGE_TIME = 4000;

worker.addEventListener<ExtendableEvent>("install", (event) => event.waitUntil(worker.skipWaiting()));
worker.addEventListener<ExtendableEvent>("activate", (event) => event.waitUntil(worker.clients.claim()));

// ---------------------------------------------------------------------------
// Notifications
// ---------------------------------------------------------------------------

interface PushPayload {
	title?: string;
	body?: string;
	icon?: string;
	badge?: string;
	tag?: string;
	room_id?: string;
	url?: string;
	unread?: number | null;
}

worker.addEventListener<PushEvent>("push", (event) => {
	if (!event.data) return;

	let payload: PushPayload;
	try {
		payload = event.data.json() as PushPayload;
	} catch {
		payload = { body: event.data.text() };
	}

	const options = {
		body: payload.body || "",
		icon: payload.icon || "/assets/messaging/images/message-icon.png",
		badge: payload.badge || "/assets/messaging/images/badge-icon.png",
		tag: payload.tag || "messaging-chat-general",
		renotify: true,
		data: { room_id: payload.room_id || "", url: payload.url || DESK_CHAT },
		actions: [
			{ action: "open", title: "Open" },
			{ action: "dismiss", title: "Dismiss" },
		],
	};
	event.waitUntil(
		Promise.all([
			worker.registration.showNotification(payload.title || "New Message", options),
			typeof payload.unread === "number" && showBadge(payload.unread),
		]),
	);
});

/** The number on the icon of the installed app, where there is one. */
async function showBadge(unread: number): Promise<void> {
	try {
		await navigator.setAppBadge?.(unread);
	} catch {
		// Not allowed here, as in a browser the app is not installed from.
	}
}

/** Asks a tab to open a conversation. False when it does not answer, as a page without the chat. */
function askToOpen(client: WindowClient, room_id: string): Promise<boolean> {
	return new Promise((resolve) => {
		const channel = new MessageChannel();
		channel.port1.addEventListener("message", () => resolve(true));
		channel.port1.start();
		setTimeout(() => resolve(false), ANSWER_TIME);
		client.postMessage({ type: "MESSAGING_OPEN_ROOM", room_id }, [channel.port2]);
	});
}

const isApp = (client: WindowClient): boolean => new URL(client.url).pathname === PAGE;
const isDesk = (client: WindowClient): boolean => new URL(client.url).pathname.startsWith(DESK);

async function openRoom({ room_id, url }: { room_id: string; url: string }): Promise<unknown> {
	const tabs = await worker.clients.matchAll({ type: "window", includeUncontrolled: true });
	// Where this browser's notifications open: the app or the desk, never the other one.
	const wanted = url.startsWith(PAGE) ? isApp : isDesk;
	const isVisible = (tab: WindowClient): number => Number(tab.visibilityState === "visible");

	for (const tab of tabs.filter(wanted).toSorted((a, b) => isVisible(b) - isVisible(a))) {
		// One after the other: the first that answers opens the conversation, and no other does.
		// oxlint-disable-next-line no-await-in-loop
		if (await askToOpen(tab, room_id)) return tab.focus();
	}
	return worker.clients.openWindow(url);
}

worker.addEventListener<ClickEvent>("notificationclick", (event) => {
	event.notification.close();
	if (event.action === "dismiss") return;
	event.waitUntil(openRoom(event.notification.data));
});

/**
 * The browser replaced the subscription. The new one reaches the server from the page, which
 * knows whose it is: see syncSubscription in chat/pushNotifications.ts.
 */
worker.addEventListener<SubscriptionChangeEvent>("pushsubscriptionchange", (event) => {
	const options = event.oldSubscription?.options;
	if (options && !event.newSubscription) {
		event.waitUntil(
			worker.registration.pushManager.subscribe({
				userVisibleOnly: options.userVisibleOnly,
				applicationServerKey: options.applicationServerKey,
			}),
		);
	}
});

// ---------------------------------------------------------------------------
// The page, offline
// ---------------------------------------------------------------------------

/** Keeps the page as it is now with the files it names, and lets go of the ones it no longer does. */
async function keepPage(assets: string[]): Promise<void> {
	const cache = await caches.open(CACHE);
	const missing = await Promise.all(assets.map(async (url) => ((await cache.match(url)) ? [] : [url])));
	await cache.addAll(missing.flat());
	// "manual", so that the login page is never kept in its place.
	const fresh = await fetch(PAGE, { redirect: "manual", cache: "no-store" });
	if (!fresh.ok) return;
	await cache.put(PAGE, fresh);
	for (const { url } of await cache.keys()) {
		const { pathname } = new URL(url);
		// Fonts and images are kept as they are asked for; a bundle's address changes with each build.
		const isOld = /\/messaging-portal\.bundle\.[^/]+\.(js|css)$/.test(pathname);
		// oxlint-disable-next-line no-await-in-loop
		if (isOld && !assets.includes(pathname)) await cache.delete(url);
	}
}

async function forgetPage(): Promise<void> {
	await (await caches.open(CACHE)).delete(PAGE);
}

/** The page from the server, or the kept one when that does not answer, or not soon. */
async function page(event: FetchEvent): Promise<Response> {
	const kept = await caches.match(PAGE, { cacheName: CACHE });
	const asked = fetch(event.request).then(async (response) => {
		// The server sends nobody but a signed-out visitor elsewhere. What was kept is not theirs.
		if (response.type === "opaqueredirect") await Promise.all([forgetPage(), db.clear("kept")]);
		return response;
	});
	if (!kept) return asked;
	event.waitUntil(asked.catch(() => {}));
	const late = new Promise<null>((resolve) => setTimeout(() => resolve(null), PAGE_TIME));
	const response = await Promise.race([asked, late]).catch(() => null);
	return !response || response.status >= 500 ? kept : response;
}

/** A file from /assets: the kept one, or the server's, which is kept from then on. */
async function asset(request: Request): Promise<Response> {
	const cache = await caches.open(CACHE);
	const kept = await cache.match(request);
	if (kept) return kept;
	const response = await fetch(request);
	if (response.ok) await cache.put(request, response.clone());
	return response;
}

worker.addEventListener<FetchEvent>("fetch", (event) => {
	const { request } = event;
	const url = new URL(request.url);
	if (request.method !== "GET" || url.origin !== location.origin) return;
	if (request.mode === "navigate") {
		if (url.pathname === PAGE) event.respondWith(page(event));
	} else if (url.pathname.startsWith("/assets/")) {
		event.respondWith(asset(request));
	}
});

worker.addEventListener<WorkerMessageEvent>("message", (event) => {
	const { type, assets } = event.data ?? {};
	if (type === "MESSAGING_KEEP_PAGE" && assets) event.waitUntil(keepPage(assets).catch(() => {}));
});

// ---------------------------------------------------------------------------
// Waiting messages
// ---------------------------------------------------------------------------

/** Rejects while the server cannot be reached, so that the browser tries again later. */
async function sendWaiting(): Promise<void> {
	const { refused } = await flush();
	const tabs = await worker.clients.matchAll({ type: "window" });
	if (tabs.some((tab) => isApp(tab) && tab.visibilityState === "visible")) return;
	await Promise.all(
		refused.map(({ roomId, error }) =>
			worker.registration.showNotification("Message not sent", {
				body: error,
				icon: "/assets/messaging/images/message-icon.png",
				badge: "/assets/messaging/images/badge-icon.png",
				tag: `messaging-failed-${roomId}`,
				data: { room_id: roomId, url: `${PAGE}#room=${encodeURIComponent(roomId)}` },
			}),
		),
	);
}

worker.addEventListener<ExtendableEvent & { tag: string }>("sync", (event) => {
	if (event.tag === SYNC_TAG) event.waitUntil(sendWaiting());
});
