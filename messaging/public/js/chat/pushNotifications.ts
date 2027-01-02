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

import { host } from "./host";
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
 * One worker for the desk and the standalone app (../portal/worker.ts), so that a browser that has
 * both gets each notification once. The desk is outside its scope, which push messages do not
 * mind: they reach the worker, and it reaches the desk's tabs, all the same.
 */
const WORKER_URL = "/messaging/sw.js";
const WORKER_SCOPE = "/messaging";
/** Where the desk's worker was before the app had one. */
const OLD_WORKER_SCOPE = "/assets/messaging/js/chat/";

let swRegistration: ServiceWorkerRegistration | null = null;

/** Register (or retrieve) the messaging service worker. */
export async function registerServiceWorker(): Promise<ServiceWorkerRegistration | null> {
	if (!("serviceWorker" in navigator)) return null;

	try {
		swRegistration = await navigator.serviceWorker.register(WORKER_URL, { scope: WORKER_SCOPE });
		await retireOldWorker();
		return swRegistration;
	} catch (err) {
		console.error("[Messaging] Service worker registration failed:", err);
		return swRegistration;
	}
}

/** Moves the subscription of the worker the desk used to have, if it had one, to this one. */
async function retireOldWorker(): Promise<void> {
	const old = await navigator.serviceWorker.getRegistration(OLD_WORKER_SCOPE);
	if (!old || new URL(old.scope).pathname !== OLD_WORKER_SCOPE) return;
	const subscription = await old.pushManager?.getSubscription();
	if (subscription) {
		if (isOwn() && !(await subscribe("Desk"))) return;
		await subscription.unsubscribe();
		await removeSubscription(subscription.endpoint);
	}
	await old.unregister();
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
		host().showChat();
	});
}

// ---------------------------------------------------------------------------
// VAPID key
// ---------------------------------------------------------------------------

let cachedVapidKey: string | null = null;

async function getVapidPublicKey(): Promise<string> {
	if (cachedVapidKey) return cachedVapidKey;

	const key = await host().call<string>(`${PUSH_API}.get_vapid_public_key`);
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
	opensIn?: OpensIn;
}

/** Where a click on a notification opens the conversation. */
type OpensIn = "Desk" | "App";

const removeSubscription = (endpoint: string): Promise<unknown> =>
	host().call(`${PUSH_API}.remove_push_subscription`, { endpoint }, { quiet: true });

function savedSubscription(): SavedSubscription | null {
	try {
		return JSON.parse(localStorage.getItem(SAVED_KEY) ?? "null") as SavedSubscription | null;
	} catch {
		return null;
	}
}

/** Whether this browser's subscription is this user's, as far as it is known whose it is. */
const isOwn = (): boolean => (savedSubscription()?.user ?? host().user) === host().user;

async function saveSubscription(subscription: PushSubscription, opensIn: OpensIn): Promise<void> {
	await host().call(`${PUSH_API}.save_push_subscription`, {
		subscription: JSON.stringify(subscription.toJSON()),
		opens_in: opensIn,
	});
	const saved: SavedSubscription = { user: host().user, endpoint: subscription.endpoint, opensIn };
	localStorage.setItem(SAVED_KEY, JSON.stringify(saved));
}

/** Whether this is the app, opened from a phone's home screen or a computer's launcher. */
export const isInstalled = (): boolean => window.matchMedia("(display-mode: standalone)").matches;

/**
 * Give the server the subscription the browser has now, when it replaced this user's, or when its
 * notifications are to open in the app from now on, as it is installed.
 */
async function syncSubscription(subscription: PushSubscription): Promise<void> {
	const saved = savedSubscription();
	if (!saved || saved.user !== host().user) return;
	const before = saved.opensIn ?? "Desk";
	const opensIn = host().standalone && isInstalled() ? "App" : before;
	const replaced = saved.endpoint !== subscription.endpoint;
	if (!replaced && opensIn === before) return;
	await saveSubscription(subscription, opensIn);
	if (replaced) await removeSubscription(saved.endpoint);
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

	const permission = await Notification.requestPermission();
	if (permission !== "granted") {
		return false;
	}

	return subscribe(host().standalone ? "App" : "Desk");
}

/** Subscribes, once the user has allowed notifications. */
async function subscribe(opensIn: OpensIn): Promise<boolean> {
	const registration = (await getRegistration()) ?? (await registerServiceWorker());
	if (!registration || getPermissionState() !== "granted") return false;

	try {
		const vapidKey = await getVapidPublicKey();
		await untilActive(registration);
		const subscription = await registration.pushManager.subscribe({
			userVisibleOnly: true,
			applicationServerKey: urlBase64ToUint8Array(vapidKey) as BufferSource,
		});
		await saveSubscription(subscription, opensIn);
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
			await removeSubscription(subscription.endpoint);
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
	// Another user of this browser may have been the one to subscribe.
	if (!subscription || !isOwn()) return false;
	try {
		await syncSubscription(subscription);
	} catch (err) {
		// The next time the chat opens tries again.
		console.error("[Messaging] Push subscription not saved:", err);
	}
	return true;
}
