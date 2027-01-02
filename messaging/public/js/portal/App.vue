<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!-- The desk's chat with what the desk has around it: notices, questions and a menu. -->
<template>
	<div class="portal messaging-chat-root">
		<p v-if="!online" class="portal-strip" role="status">
			<span v-html="icon('cloud-off')" />
			{{ __("You are offline. Messages you send will go out once you are connected.") }}
		</p>
		<div v-else-if="offerNotifications" class="portal-strip">
			<span v-html="icon('bell')" />
			<span class="portal-strip-text">{{ __("Get notified when new messages arrive.") }}</span>
			<button type="button" class="portal-button portal-button-primary" @click="toggleNotifications">
				{{ __("Enable") }}
			</button>
			<button type="button" class="portal-button" @click="dismissOffer">{{ __("Not now") }}</button>
		</div>

		<ChatView class="portal-chat" @more="openMenu" />

		<div class="portal-notices" role="status">
			<p v-for="notice in notices" :key="notice.id" class="portal-notice" :data-tone="notice.tone">
				{{ notice.text }}
			</p>
		</div>

		<Sheet v-if="menuOpen" :label="__('More')" @close="menuOpen = false">
			<p class="portal-user">{{ boot.full_name }}</p>
			<button
				v-for="item in menu"
				:key="item.label"
				type="button"
				class="portal-item"
				:disabled="item.disabled"
				@click="item.run"
			>
				<span v-html="icon(item.icon, 'md')" />
				{{ item.label }}
			</button>
			<p v-if="installHint" class="portal-hint">{{ installHint }}</p>
		</Sheet>

		<Sheet v-if="question" :label="question.text" @close="answer(false)">
			<p class="portal-question">{{ question.text }}</p>
			<div class="portal-actions">
				<button type="button" class="portal-button" @click="answer(false)">{{ __("Cancel") }}</button>
				<button type="button" class="portal-button portal-button-primary" @click="answer(true)">
					{{ __("Yes") }}
				</button>
			</div>
		</Sheet>

		<ContactForm
			v-if="newContact"
			:room="newContact.room"
			@created="onContactCreated"
			@close="newContact = null"
		/>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import ChatView from "../chat/ChatView.vue";
import { icon, type IconName } from "../chat/icons";
import {
	getPermissionState,
	isInstalled,
	isPushSupported,
	isSubscribed,
	subscribeToPush,
	unsubscribeFromPush,
} from "../chat/pushNotifications";
import { boot } from "./boot";
import ContactForm from "./ContactForm.vue";
import { forget, waitingCount } from "./host";
import Sheet from "./Sheet.vue";
import { ask, newContact, notices, notify, online, question } from "./state";

// A global of the page, which a template does not see by itself.
const { __ } = window;

// ---------------------------------------------------------------------------
// Notifications
// ---------------------------------------------------------------------------

const OFFER_DISMISSED = "messaging_push_banner_dismissed";

const subscribed = ref(false);
const subscribing = ref(false);
const offerNotifications = ref(false);

onMounted(async () => {
	subscribed.value = await isSubscribed();
	offerNotifications.value =
		isPushSupported() &&
		!subscribed.value &&
		getPermissionState() === "default" &&
		!localStorage.getItem(OFFER_DISMISSED);
});

function dismissOffer(): void {
	offerNotifications.value = false;
	localStorage.setItem(OFFER_DISMISSED, "1");
}

async function toggleNotifications(): Promise<void> {
	offerNotifications.value = false;
	menuOpen.value = false;
	subscribing.value = true;
	try {
		if (subscribed.value) {
			subscribed.value = !(await unsubscribeFromPush());
			if (!subscribed.value) notify(__("Notifications disabled."), "info");
		} else {
			subscribed.value = await subscribeToPush();
			if (subscribed.value) notify(__("Notifications enabled!"), "success");
			else notify(__("Could not enable notifications. Check browser permissions."), "warning");
		}
	} finally {
		subscribing.value = false;
	}
}

// ---------------------------------------------------------------------------
// Installing
// ---------------------------------------------------------------------------

interface InstallPrompt extends Event {
	prompt: () => Promise<{ outcome: "accepted" | "dismissed" }>;
}

/** What the browser offers to install the app with, where it does: not on iOS. */
const installPrompt = ref<InstallPrompt | null>(null);
window.addEventListener("beforeinstallprompt", (event) => {
	event.preventDefault();
	installPrompt.value = event as InstallPrompt;
});
window.addEventListener("appinstalled", () => (installPrompt.value = null));

const isApple = /iPhone|iPad|iPod/.test(navigator.userAgent);
const installHint = computed(() =>
	isApple && !isInstalled()
		? __("To install the app, tap Share in Safari, then Add to Home Screen. Notifications need that.")
		: "",
);

async function install(): Promise<void> {
	menuOpen.value = false;
	const prompt = installPrompt.value;
	installPrompt.value = null;
	await prompt?.prompt();
}

// ---------------------------------------------------------------------------
// The menu
// ---------------------------------------------------------------------------

interface Item {
	label: string;
	icon: IconName;
	run: () => void;
	disabled?: boolean;
}

const menuOpen = ref(false);
const openMenu = (): void => void (menuOpen.value = true);

const menu = computed<Item[]>(() => {
	const items: Item[] = [];
	if (isPushSupported()) {
		items.push({
			label: subscribed.value ? __("Turn Off Notifications") : __("Turn On Notifications"),
			icon: subscribed.value ? "bell-off" : "bell",
			run: toggleNotifications,
			disabled: subscribing.value || !online.value,
		});
	}
	if (installPrompt.value) items.push({ label: __("Install App"), icon: "download", run: install });
	items.push(
		{
			label: __("Open Desk"),
			icon: "layout-grid",
			run: () => {
				menuOpen.value = false;
				window.open("/desk/messaging", "_blank", "noopener");
			},
		},
		{ label: __("Sign Out"), icon: "log-out", run: signOut, disabled: !online.value },
	);
	return items;
});

/** Signs out and takes everything of this user's off the device, notifications included. */
async function signOut(): Promise<void> {
	menuOpen.value = false;
	// Null where the browser has no storage, as in some private windows: nothing is kept there.
	const waiting = await waitingCount().catch(() => null);
	if (waiting && !(await ask(__("Sign out? {0} unsent messages will be lost.", [String(waiting)])))) {
		return;
	}
	if (subscribed.value) {
		if (!(await unsubscribeFromPush())) {
			notify(__("Could not turn off notifications. Try again."), "error");
			return;
		}
		subscribed.value = false;
	}
	try {
		if (waiting !== null) await forget();
	} catch (error) {
		console.error("[Messaging] The conversations could not be removed from this device:", error);
		const anyway = __("The conversations on this device could not be removed. Sign out anyway?");
		if (!(await ask(anyway))) return;
	}
	await Promise.allSettled([caches.delete("messaging-page"), navigator.clearAppBadge?.()]);
	window.location.href = "/logout";
}

// ---------------------------------------------------------------------------
// Questions and contacts
// ---------------------------------------------------------------------------

function answer(yes: boolean): void {
	question.value?.answer(yes);
	question.value = null;
}

function onContactCreated(name: string): void {
	newContact.value?.created(name);
	newContact.value = null;
	notify(__("Contact created"), "success");
}
</script>

<style>
.portal-strip {
	display: flex;
	flex: none;
	align-items: center;
	gap: 8px;
	margin: 0;
	padding: 8px 16px;
	border-bottom: 1px solid var(--border-color);
	background: var(--surface-gray-2);
	color: var(--text-muted);
	font-size: var(--text-sm);
}

.portal-strip-text {
	flex: 1;
}

.portal-button {
	flex: none;
	min-height: 32px;
	padding: 4px 12px;
	border: 0;
	border-radius: var(--border-radius);
	background: var(--surface-gray-3);
	color: var(--text-color);
	font-size: var(--text-md);
	cursor: pointer;
}

.portal-button-primary {
	background: var(--primary);
	color: var(--neutral);
}

.portal-button:disabled {
	opacity: 0.5;
}

.portal-notices {
	position: fixed;
	inset-inline: 16px;
	top: calc(12px + env(safe-area-inset-top));
	z-index: 1200;
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 8px;
	pointer-events: none;
}

.portal-notice {
	max-width: 480px;
	margin: 0;
	padding: 10px 14px;
	border-inline-start: 3px solid var(--blue-500);
	border-radius: var(--border-radius);
	background: var(--primary);
	box-shadow: var(--shadow-lg);
	color: var(--neutral);
	font-size: var(--text-md);
}

.portal-notice[data-tone="success"] {
	border-color: var(--green-500);
}

.portal-notice[data-tone="error"] {
	border-color: var(--red-500);
}

.portal-notice[data-tone="warning"] {
	border-color: var(--orange-500);
}

.portal-user,
.portal-hint {
	margin: 0;
	padding: 4px 12px 10px;
	color: var(--text-muted);
	font-size: var(--text-sm);
}

.portal-hint {
	padding-top: 10px;
}

.portal-item {
	display: flex;
	align-items: center;
	gap: 12px;
	width: 100%;
	min-height: 48px;
	padding: 8px 12px;
	border: 0;
	border-radius: var(--border-radius);
	background: transparent;
	color: var(--text-color);
	font-size: var(--text-lg);
	text-align: start;
	cursor: pointer;
}

.portal-item:hover {
	background: var(--fg-hover-color);
}

.portal-item:disabled {
	opacity: 0.5;
}

.portal-question {
	margin: 0;
	padding: 8px 4px 20px;
	font-size: var(--text-lg);
}

.portal-actions {
	display: flex;
	justify-content: flex-end;
	gap: 8px;
}

.portal-actions .portal-button {
	min-height: 40px;
	padding-inline: 20px;
}
</style>
