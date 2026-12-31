// Copyright (c) 2025, Avunu LLC
// License: MIT. See license.txt

/**
 * Push notification client module.
 *
 * Handles:
 * - Service worker registration
 * - Notification permission requests
 * - Push subscription management (subscribe / unsubscribe)
 * - VAPID public key retrieval from server
 */

import { requestedRoom } from "./requestedRoom";

const PUSH_API = "messaging.messaging.api.chat.push";

// ---------------------------------------------------------------------------
// Feature detection
// ---------------------------------------------------------------------------

/** Check if the browser supports push notifications. */
export function isPushSupported(): boolean {
	return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

/** Current notification permission state. */
export function getPermissionState(): NotificationPermission {
	if (!("Notification" in window)) return "denied";
	return Notification.permission;
}

// ---------------------------------------------------------------------------
// Service Worker
// ---------------------------------------------------------------------------

/**
 * The folder the worker is served from is also its scope, the widest a browser allows it without a
 * header from the server. The desk is outside it, which push messages do not mind: they reach the
 * worker, and it reaches the desk's tabs, all the same.
 */
const WORKER_SCOPE = "/assets/messaging/js/chat/";
const WORKER_URL = `${WORKER_SCOPE}sw-messaging.js`;

let swRegistration: ServiceWorkerRegistration | null = null;

/** Register (or retrieve) the messaging service worker. */
export async function registerServiceWorker(): Promise<ServiceWorkerRegistration | null> {
	if (!("serviceWorker" in navigator)) return null;

	try {
		swRegistration = await navigator.serviceWorker.register(WORKER_URL);
		return swRegistration;
	} catch (err) {
		console.error("[Messaging] Service worker registration failed:", err);
		return null;
	}
}

async function getRegistration(): Promise<ServiceWorkerRegistration | null> {
	swRegistration ??= (await navigator.serviceWorker?.getRegistration(WORKER_SCOPE)) ?? null;
	return swRegistration;
}

/** A subscription needs an active worker, and `serviceWorker.ready` waits only for one in scope. */
async function untilActive(registration: ServiceWorkerRegistration): Promise<void> {
	const worker = registration.installing ?? registration.waiting;
	if (registration.active || !worker) return;
	await new Promise<void>((resolve, reject) => {
		worker.addEventListener("statechange", () => {
			if (worker.state === "activated") resolve();
			if (worker.state === "redundant") reject(new Error("The service worker was not installed"));
		});
	});
}

/** Open the conversation of a notification that was clicked, whatever page of the desk is open. */
export function listenForNotificationClicks(): void {
	navigator.serviceWorker?.addEventListener("message", (event: MessageEvent) => {
		const data = event.data as { type?: string; room_id?: string } | null;
		if (data?.type !== "MESSAGING_OPEN_ROOM") return;
		// The answer the worker waits for before it opens a new tab instead.
		event.ports[0]?.postMessage(true);
		requestedRoom.value = data.room_id || null;
		frappe.set_route("List", "Communication", "Chat");
	});
}

// ---------------------------------------------------------------------------
// VAPID key
// ---------------------------------------------------------------------------

let cachedVapidKey: string | null = null;

async function getVapidPublicKey(): Promise<string> {
	if (cachedVapidKey) return cachedVapidKey;

	const key = await frappe.xcall<string>(`${PUSH_API}.get_vapid_public_key`);
	cachedVapidKey = key;
	return key;
}

/**
 * Convert a base64url-encoded string to a Uint8Array
 * (needed for PushManager.subscribe applicationServerKey).
 */
function urlBase64ToUint8Array(base64String: string): Uint8Array {
	const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
	const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
	const rawData = atob(base64);
	const outputArray = new Uint8Array(rawData.length);
	for (let i = 0; i < rawData.length; i++) {
		outputArray[i] = rawData.charCodeAt(i);
	}
	return outputArray;
}

// ---------------------------------------------------------------------------
// The subscription the server has
// ---------------------------------------------------------------------------

const SAVED_KEY = "messaging_push_subscription";

/** Whose subscription this browser gave the server last, and which. */
interface SavedSubscription {
	user: string;
	endpoint: string;
}

function savedSubscription(): SavedSubscription | null {
	try {
		return JSON.parse(localStorage.getItem(SAVED_KEY) ?? "null") as SavedSubscription | null;
	} catch {
		return null;
	}
}

async function saveSubscription(subscription: PushSubscription): Promise<void> {
	await frappe.xcall(`${PUSH_API}.save_push_subscription`, {
		subscription: JSON.stringify(subscription.toJSON()),
	});
	const saved: SavedSubscription = { user: frappe.session.user ?? "", endpoint: subscription.endpoint };
	localStorage.setItem(SAVED_KEY, JSON.stringify(saved));
}

/** Give the server the subscription the browser has now, when it replaced this user's. */
async function syncSubscription(subscription: PushSubscription): Promise<void> {
	const saved = savedSubscription();
	if (!saved || saved.user !== frappe.session.user) return;
	if (saved.endpoint === subscription.endpoint) return;
	await saveSubscription(subscription);
	await frappe.xcall(`${PUSH_API}.remove_push_subscription`, { endpoint: saved.endpoint });
}

// ---------------------------------------------------------------------------
// Subscribe / Unsubscribe
// ---------------------------------------------------------------------------

/**
 * Request notification permission and subscribe for push.
 * Returns true if the subscription was successful.
 */
export async function subscribeToPush(): Promise<boolean> {
	if (!isPushSupported()) {
		console.warn("[Messaging] Push notifications are not supported in this browser.");
		return false;
	}

	// 1. Request permission
	const permission = await Notification.requestPermission();
	if (permission !== "granted") {
		return false;
	}

	// 2. Register SW if needed
	const registration = (await getRegistration()) ?? (await registerServiceWorker());
	if (!registration) return false;

	// 3. Get VAPID key from server
	const vapidKey = await getVapidPublicKey();
	if (!vapidKey) {
		console.error("[Messaging] VAPID public key not available.");
		return false;
	}

	// 4. Subscribe to push
	try {
		await untilActive(registration);
		const subscription = await registration.pushManager.subscribe({
			userVisibleOnly: true,
			applicationServerKey: urlBase64ToUint8Array(vapidKey) as BufferSource,
		});

		// 5. Send subscription to server
		await saveSubscription(subscription);

		return true;
	} catch (err) {
		console.error("[Messaging] Push subscribe failed:", err);
		return false;
	}
}

/**
 * Unsubscribe from push notifications.
 */
export async function unsubscribeFromPush(): Promise<boolean> {
	const registration = await getRegistration();
	if (!registration) return true;

	try {
		const subscription = await registration.pushManager.getSubscription();
		if (subscription) {
			await subscription.unsubscribe();
			// Tell the server to remove the subscription
			await frappe.xcall(`${PUSH_API}.remove_push_subscription`, {
				endpoint: subscription.endpoint,
			});
			localStorage.removeItem(SAVED_KEY);
		}
		return true;
	} catch (err) {
		console.error("[Messaging] Push unsubscribe failed:", err);
		return false;
	}
}

/**
 * Check if the user currently has an active push subscription.
 */
export async function isSubscribed(): Promise<boolean> {
	if (!isPushSupported()) return false;
	if (getPermissionState() !== "granted") return false;

	const subscription = await (await getRegistration())?.pushManager.getSubscription();
	if (!subscription) return false;
	try {
		await syncSubscription(subscription);
	} catch (err) {
		// The next time the chat opens tries again.
		console.error("[Messaging] Push subscription not saved:", err);
	}
	return true;
}

export default {
	isPushSupported,
	getPermissionState,
	registerServiceWorker,
	listenForNotificationClicks,
	subscribeToPush,
	unsubscribeFromPush,
	isSubscribed,
};
