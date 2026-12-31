<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<template>
	<div class="chat-container">
		<div class="chat-toolbar">
			<div class="toolbar-left">
				<h3 class="toolbar-title">{{ __("Messages") }}</h3>
				<span v-if="unreadCount > 0" class="unread-badge">{{ unreadCount }}</span>
			</div>
			<div class="toolbar-right">
				<select v-model="folder" class="chat-filter" :aria-label="__('Folder')">
					<option value="Inbox">{{ __("Inbox") }}</option>
					<option value="Archived">{{ __("Archived") }}</option>
					<option value="Spam">{{ __("Spam") }}</option>
				</select>
				<select v-model="medium" class="chat-filter" :aria-label="__('Medium')">
					<option value="All">{{ __("All Messages") }}</option>
					<option value="Email">{{ __("Email") }}</option>
					<option value="SMS">{{ __("SMS") }}</option>
					<option value="Phone">{{ __("Phone") }}</option>
				</select>
			</div>
		</div>

		<ChatWindow
			v-if="currentUser"
			:current-user="{ id: currentUser._id }"
			:chats="chats"
			:chat="currentRoom && toChat(currentRoom)"
			:messages="chatMessages"
			:chat-actions="roomActions(folder, permissions)"
			:message-actions="messageActions(permissions)"
			:theme="{ base: isDark ? 'dark' : 'light', overrides: deskStyles }"
			:loading-chats="loadingRooms"
			:chats-loaded="roomsLoaded"
			:loading-messages="loadingMessages"
			:messages-loaded="messagesLoaded"
			@open-chat="onOpenRoom"
			@search="search = $event"
			@fetch-more-chats="fetchMoreRooms"
			@fetch-messages="fetchOlderMessages"
			@chat-action="(action, id) => onRoomAction(action as RoomActionId, id)"
			@message-action="(action, id) => onMessageAction(action as MessageActionId, id)"
			@chat-menu="openRoomMenu"
			@message-menu="openMessageMenu"
			@download-file="openInNewTab"
		>
			<template #footer>
				<ChatFooter
					v-if="currentRoom && permissions.create"
					:room-id="currentRoom.roomId"
					:reply-message="replyTo"
					:placeholder="__('Type a message...')"
					:send="onSend"
					@clear-reply="replyTo = null"
				/>
			</template>
		</ChatWindow>

		<ContextMenu
			v-if="menu"
			:key="menu.key"
			:items="menu.items"
			:x="menu.x"
			:y="menu.y"
			:label="menu.label"
			@select="onMenuSelect"
			@close="menu = null"
		/>

		<!-- Side panel for Communication details. The class scopes the app's styles (postcss.config.mjs). -->
		<Teleport to="body">
			<div v-if="selectedMessage" class="messaging-chat-root">
				<div class="comm-panel-overlay" @click="selectedMessage = null">
					<div class="comm-panel" @click.stop>
						<div class="comm-panel-header">
							<h4>{{ __("Communication Details") }}</h4>
							<button class="close-btn" :title="__('Close')" @click="selectedMessage = null">&times;</button>
						</div>
						<div class="comm-panel-body">
							<div class="comm-details">
								<div class="detail-row">
									<label>{{ __("Type") }}:</label>
									<span>{{ selectedMessage.communicationMedium }}</span>
								</div>
								<div class="detail-row">
									<label>{{ __("Direction") }}:</label>
									<span>{{ selectedMessage.sentOrReceived }}</span>
								</div>
								<div v-if="selectedMessage.subject" class="detail-row">
									<label>{{ __("Subject") }}:</label>
									<span>{{ selectedMessage.subject }}</span>
								</div>
								<div class="detail-row">
									<label>{{ __("Date") }}:</label>
									<span>{{ selectedMessage.date }} {{ selectedMessage.timestamp }}</span>
								</div>
								<div
									v-if="selectedMessage.referenceDoctype && selectedMessage.referenceName"
									class="detail-row"
								>
									<label>{{ __("Reference") }}:</label>
									<a
										:href="
											frappe.utils.get_form_link(
												selectedMessage.referenceDoctype,
												selectedMessage.referenceName,
											)
										"
										target="_blank"
									>
										{{ selectedMessage.referenceDoctype }}:
										{{ selectedMessage.referenceName }}
									</a>
								</div>
								<div class="detail-row actions">
									<a
										:href="communicationLink(selectedMessage._id)"
										class="btn btn-default btn-sm"
										target="_blank"
									>
										{{ __("Open Communication") }}
									</a>
								</div>
							</div>
						</div>
					</div>
				</div>
			</div>
		</Teleport>

		<ContactPanel :show="contactRoom !== null" :room="contactRoom" @close="contactRoom = null" />
	</div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import {
	messageActions,
	roomActions,
	type ChatPermissions,
	type MenuItem,
	type MessageActionId,
	type RoomActionId,
} from "./actions";
import { plainText, toChat, toMessage } from "./adapter";
import type { RoomEndpoint } from "./api";
import ChatFooter from "./ChatFooter.vue";
import ChatWindow from "./ChatWindow.vue";
import ContactPanel from "./ContactPanel.vue";
import ContextMenu from "./ContextMenu.vue";
import { requestedRoom, takeRoomFromUrl } from "./requestedRoom";
import { deskStyles } from "./theme";
import type { ActionResponse, Message, ReplyMessage, Room, SendMessageEvent } from "./types";
import { useChat } from "./useChat";

// Globals of the desk, which a template does not see by itself.
const { __, frappe } = window;

const {
	currentUser,
	rooms,
	currentRoom,
	messages,
	loadingRooms,
	loadingMessages,
	roomsLoaded,
	messagesLoaded,
	search,
	medium,
	folder,
	unreadCount,
	initialize,
	fetchMoreRooms,
	openRoom,
	fetchOlderMessages,
	send,
	markRead,
	markUnread,
	moveRoom,
	removeMessage,
} = useChat();

const permissions: ChatPermissions = {
	create: frappe.model.can_create("Communication"),
	write: frappe.model.can_write("Communication"),
	delete: frappe.model.can_delete("Communication"),
};

const replyTo = ref<ReplyMessage | null>(null);
const selectedMessage = ref<Message | null>(null);
const contactRoom = ref<Room | null>(null);

const chats = computed(() => rooms.value.map(toChat));
const chatMessages = computed(() => {
	const id = currentUser.value?._id ?? "";
	return messages.value.map((message) => toMessage(message, id));
});

// ---------------------------------------------------------------------------
// Conversations
// ---------------------------------------------------------------------------

function onOpenRoom(roomId: string): void {
	// A reply answers a message of the conversation it was started in.
	if (roomId !== currentRoom.value?.roomId) replyTo.value = null;
	openRoom(roomId);
}

/** Open the conversation a notification asks for, once there is a user to open it as. */
watch([requestedRoom, currentUser], ([roomId, user]) => {
	if (!roomId || !user) return;
	requestedRoom.value = null;
	onOpenRoom(roomId);
});

const confirmed = (question: string): Promise<boolean> =>
	new Promise((resolve) => {
		frappe.confirm(
			question,
			() => resolve(true),
			() => resolve(false),
		);
	});

/** Runs an action and says how it went. The server's own errors reach the user through frappe.call. */
async function report(action: Promise<ActionResponse>, done: string): Promise<void> {
	try {
		const result = await action;
		frappe.show_alert(
			result.success
				? { message: done, indicator: "green" }
				: { message: result.error || __("That did not work"), indicator: "red" },
		);
	} catch {
		// api.ts has logged it.
	}
}

/** The actions that take a conversation out of the folder on screen. */
const MOVES: Partial<Record<RoomActionId, { endpoint: RoomEndpoint; done: string; question?: string }>> = {
	archive: { endpoint: "archive_room", done: __("Conversation archived") },
	unarchive: { endpoint: "unarchive_room", done: __("Conversation moved to the inbox") },
	markSpam: {
		endpoint: "mark_room_spam",
		done: __("Conversation marked as spam"),
		question: __("Mark this conversation as spam? Later messages from this sender go to Spam too."),
	},
	unmarkSpam: { endpoint: "unmark_room_spam", done: __("Conversation is no longer spam") },
	delete: {
		endpoint: "delete_room",
		done: __("Conversation deleted"),
		question: __("Delete this conversation and all of its messages?"),
	},
};

async function onRoomAction(action: RoomActionId, roomId: string): Promise<void> {
	const move = MOVES[action];
	if (move) {
		if (move.question && !(await confirmed(move.question))) return;
		await report(moveRoom(move.endpoint, roomId), move.done);
	} else if (action === "openContact") {
		contactRoom.value = findRoom(roomId);
	} else if (action === "markRead") {
		await markRead(roomId);
	} else if (action === "markUnread") {
		await report(markUnread(roomId), __("Marked as unread"));
	}
}

const findRoom = (roomId: string): Room | null =>
	rooms.value.find((room) => room.roomId === roomId) ??
	(currentRoom.value?.roomId === roomId ? currentRoom.value : null);

// ---------------------------------------------------------------------------
// Messages
// ---------------------------------------------------------------------------

async function onSend(event: SendMessageEvent): Promise<boolean> {
	const reply = replyTo.value;
	replyTo.value = null;
	const sent = await send(event);
	if (!sent && currentRoom.value?.roomId === event.roomId) replyTo.value ??= reply;
	return sent;
}

async function onMessageAction(action: MessageActionId, id: string): Promise<void> {
	const message = messages.value.find((one) => one._id === id);
	if (!message) return;

	switch (action) {
		case "reply":
			replyTo.value = {
				_id: message._id,
				content: message.content ?? "",
				senderId: message.senderId,
				username: message.username,
			};
			break;
		case "copy":
			frappe.utils.copy_to_clipboard(plainText(message.content ?? ""));
			break;
		case "viewDetails":
			selectedMessage.value = message;
			break;
		case "openCommunication":
			openInNewTab(communicationLink(id));
			break;
		case "delete":
			if (!(await confirmed(__("Delete this message?")))) return;
			await report(removeMessage(id), __("Message deleted"));
			if (replyTo.value?._id === id) replyTo.value = null;
			break;
	}
}

const communicationLink = (name: string): string => frappe.utils.get_form_link("Communication", name);

function openInNewTab(url: string): void {
	window.open(url, "_blank", "noopener");
}

// ---------------------------------------------------------------------------
// The right-click menu
// ---------------------------------------------------------------------------

interface OpenMenu {
	/** Opening another menu starts a new one, at its own place. */
	key: string;
	x: number;
	y: number;
	label: string;
	items: MenuItem[];
	run: (id: string) => void;
}

const menu = ref<OpenMenu | null>(null);

function openRoomMenu(event: MouseEvent, roomId: string): void {
	const room = findRoom(roomId);
	if (!room) return;
	menu.value = {
		key: `${roomId}:${event.timeStamp}`,
		x: event.clientX,
		y: event.clientY,
		label: room.roomName,
		items: roomActions(folder.value, permissions, room),
		run: (id) => onRoomAction(id as RoomActionId, roomId),
	};
}

function openMessageMenu(event: MouseEvent, id: string): void {
	const message = messages.value.find((one) => one._id === id);
	if (!message) return;
	menu.value = {
		key: `${id}:${event.timeStamp}`,
		x: event.clientX,
		y: event.clientY,
		label: __("Message actions"),
		items: messageActions(permissions, message),
		run: (action) => onMessageAction(action as MessageActionId, id),
	};
}

function onMenuSelect(item: MenuItem): void {
	const run = menu.value?.run;
	menu.value = null;
	run?.(item.id);
}

// ---------------------------------------------------------------------------
// The desk's theme
// ---------------------------------------------------------------------------

/** The desk writes the theme in effect, "automatic" resolved, to data-theme. */
const isDark = ref(false);
const updateTheme = (): void => {
	isDark.value = document.documentElement.getAttribute("data-theme") === "dark";
};
const themeObserver = new MutationObserver(updateTheme);

onMounted(() => {
	updateTheme();
	themeObserver.observe(document.documentElement, { attributeFilter: ["data-theme"] });
	takeRoomFromUrl();
	initialize();
});
onBeforeUnmount(() => themeObserver.disconnect());
</script>

<style>
/* Fills #chat-view-container, which bundle.ts sizes to the viewport below the page header. */
.chat-container {
	width: 100%;
	height: 100%;
	display: flex;
	flex-direction: column;
	background: var(--bg-color);
}

.chat-toolbar {
	display: flex;
	justify-content: space-between;
	align-items: center;
	padding: 12px 16px;
	background: var(--card-bg);
	border-bottom: 1px solid var(--border-color);
}

.toolbar-left {
	display: flex;
	align-items: center;
	gap: 8px;
}

.toolbar-right {
	display: flex;
	align-items: center;
	gap: 8px;
}

.toolbar-title {
	margin: 0;
	font-size: var(--text-xl);
	font-weight: var(--weight-semibold);
	color: var(--text-color);
}

.unread-badge {
	background: var(--bg-red);
	color: var(--text-on-red);
	font-size: var(--text-xs);
	font-weight: var(--weight-semibold);
	padding: 2px 8px;
	border-radius: var(--border-radius-md);
	min-width: 20px;
	text-align: center;
}

.chat-filter {
	height: 28px;
	/* room for the arrow frappe-ui's form reset draws */
	padding: 0 28px 0 8px;
	border: 1px solid var(--border-color);
	border-radius: var(--border-radius);
	background-color: var(--control-bg);
	color: var(--text-color);
	font-size: var(--text-md);
	cursor: pointer;
}

/* Communication panel */
.comm-panel-overlay {
	position: fixed;
	top: 0;
	left: 0;
	right: 0;
	bottom: 0;
	background: var(--black-overlay-500);
	z-index: 1000;
	display: flex;
	justify-content: flex-end;
}

.comm-panel {
	width: 400px;
	max-width: 90vw;
	background: var(--fg-color);
	height: 100%;
	box-shadow: var(--shadow-lg);
	display: flex;
	flex-direction: column;
}

.comm-panel-header {
	display: flex;
	justify-content: space-between;
	align-items: center;
	padding: 16px;
	border-bottom: 1px solid var(--border-color);
}

.comm-panel-header h4 {
	margin: 0;
}

.close-btn {
	background: none;
	border: none;
	font-size: var(--text-3xl);
	cursor: pointer;
	color: var(--text-muted);
	line-height: 1;
	padding: 0;
}

.comm-panel-body {
	flex: 1;
	overflow-y: auto;
	padding: 16px;
}

.comm-details {
	display: flex;
	flex-direction: column;
	gap: 12px;
}

.detail-row {
	display: flex;
	flex-direction: column;
	gap: 4px;
}

.detail-row label {
	font-size: var(--text-xs);
	font-weight: var(--weight-semibold);
	color: var(--text-muted);
	text-transform: uppercase;
}

.detail-row.actions {
	margin-top: 16px;
}

/* Scoped to .chat-container: this <style> is not `scoped`, so bare `.btn` /
   `.btn-default` selectors leak out and override the desk's core Bootstrap
   buttons wherever this bundle loads. Namespacing under the component root keeps
   the chat's own buttons styled without touching core `.btn`. */
.chat-container .btn {
	display: inline-block;
	padding: 8px 16px;
	border-radius: var(--border-radius);
	text-decoration: none;
	font-size: var(--text-md);
	cursor: pointer;
	transition: all 0.2s;
}

/* .btn-default color overrides removed: let Frappe/carbon style desk buttons
   natively so they follow the active theme. */

/* Responsive */
@media (max-width: 768px) {
	.comm-panel {
		width: 100%;
	}

	.chat-toolbar {
		flex-direction: column;
		gap: 8px;
		align-items: flex-start;
	}

	.toolbar-right {
		width: 100%;
	}

	.chat-filter {
		flex: 1;
	}
}
</style>
