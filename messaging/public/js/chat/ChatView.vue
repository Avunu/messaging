<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<template>
	<div class="chat-container">
		<ChatWindow
			v-if="currentUser"
			:current-user="{ id: currentUser._id }"
			:chats="chats"
			:chat="currentRoom && toChat(currentRoom)"
			:messages="chatMessages"
			:composing="composing"
			:theme="{ base: isDark ? 'dark' : 'light', overrides: deskStyles }"
			:loading-chats="loadingRooms"
			:chats-loaded="roomsLoaded"
			:loading-messages="loadingMessages"
			:messages-loaded="messagesLoaded"
			@open-chat="onOpenRoom"
			@fetch-more-chats="fetchMoreRooms"
			@fetch-messages="fetchOlderMessages"
			@chat-action="(action, id) => onRoomAction(action as RoomActionId, id)"
			@message-action="(action, id) => onMessageAction(action as MessageActionId, id)"
			@chat-menu="openRoomMenu"
			@message-menu="openMessageMenu"
			@download-file="openInNewTab"
		>
			<template #rail>
				<ChannelRail v-model:folder="folder" v-model:medium="medium" :unread="unreadCounts" />
			</template>
			<template #list-header>
				<ListHeader
					v-model:search="search"
					v-model:unread-only="unreadOnly"
					:title="listTitle"
					:can-compose="permissions.create"
					@compose="composing = true"
				/>
			</template>
			<template #compose>
				<NewChat @open="onOpenRoom" @close="composing = false" />
			</template>
			<template #footer>
				<ChatFooter
					v-if="currentRoom && permissions.create && currentRoom.communicationMedium !== 'Phone'"
					:is-email="isEmail"
					:suggested-subject="suggestedSubject"
					:room-id="currentRoom.roomId"
					:reply-message="replyTo"
					:placeholder="__('Type a message...')"
					:send="onSend"
					@clear-reply="replyTo = null"
					:open-in-dialog="openInDialog"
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
	</div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import {
	messageActions,
	roomActions,
	type ChatPermissions,
	type MenuPlace,
	type MenuItem,
	type MessageActionId,
	type RoomActionId,
} from "./actions";
import { plainText, toChat, toMessage } from "./adapter";
import type { RoomEndpoint } from "./api";
import { channelLabel, folderLabel, replySubject, startsThread } from "./channels";
import ChannelRail from "./ChannelRail.vue";
import ChatFooter from "./ChatFooter.vue";
import ChatWindow from "./ChatWindow.vue";
import ContextMenu from "./ContextMenu.vue";
import { createContact, openEmailDialog, openInSidePanel } from "./desk";
import ListHeader from "./ListHeader.vue";
import NewChat from "./NewChat.vue";
import { composing, requestedRoom, takeRoomFromUrl } from "./requestedRoom";
import { deskStyles } from "./theme";
import type { ActionResponse, PopOutEvent, ReplyMessage, Room, SendMessageEvent } from "./types";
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
	unreadOnly,
	unreadCounts,
	initialize,
	fetchMoreRooms,
	openRoom,
	refreshRoom,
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
	createContact: frappe.model.can_create("Contact"),
};

const replyTo = ref<ReplyMessage | null>(null);

const chats = computed(() => rooms.value.map(toChat));
const chatMessages = computed(() => {
	const id = currentUser.value?._id ?? "";
	return messages.value.map((message) => toMessage(message, id));
});

const listTitle = computed(() =>
	medium.value === "All"
		? folderLabel(folder.value)
		: __("{0}: {1}", [folderLabel(folder.value), channelLabel(medium.value)]),
);

// ---------------------------------------------------------------------------
// Conversations
// ---------------------------------------------------------------------------

function onOpenRoom(roomId: string): void {
	// A reply answers a message of the conversation it was started in.
	if (roomId !== currentRoom.value?.roomId) replyTo.value = null;
	composing.value = false;
	openRoom(roomId);
}

/** Shows who a conversation is with, or offers to add them. */
async function onOpenContact(room: Room): Promise<void> {
	if (room.contactName) {
		await openInSidePanel("Contact", room.contactName);
	} else if (permissions.createContact) {
		await createContact(room, async (name) => {
			await refreshRoom(room.roomId);
			await openInSidePanel("Contact", name);
		});
	}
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
		const room = findRoom(roomId);
		if (room) await onOpenContact(room);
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

const isEmail = computed(() => !["SMS", "Phone"].includes(currentRoom.value?.communicationMedium ?? "Email"));

/** The message the next one answers: the one being replied to, or else the conversation's last. */
const answered = computed(
	() => messages.value.find((one) => one._id === replyTo.value?._id) ?? messages.value.at(-1),
);
const suggestedSubject = computed(() => {
	const subject = answered.value?.subject;
	return isEmail.value && subject ? replySubject(subject) : "";
});

async function openInDialog(draft: PopOutEvent): Promise<boolean> {
	const room = currentRoom.value;
	if (!room) return false;
	const reply = replyTo.value;
	// As send_message does: a subject of its own starts a new thread, unless it is a given reply.
	const newThread = !reply && startsThread(draft.subject, answered.value?.subject ?? "");
	let opened = false;
	try {
		opened = await openEmailDialog({
			recipients: room.roomId.slice(room.roomId.indexOf(":") + 1),
			subject: draft.subject,
			content: draft.content,
			files: draft.files,
			answers: newThread ? undefined : answered.value?._id,
		});
	} catch (error) {
		console.error("Failed to open the e-mail dialog:", error);
	}
	if (!opened) {
		frappe.show_alert({ message: __("The e-mail dialog did not open"), indicator: "red" });
	} else if (replyTo.value === reply) {
		replyTo.value = null;
	}
	return opened;
}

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
			await openInSidePanel("Communication", id);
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
// The menu of a right-click or a menu button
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

function openRoomMenu({ x, y }: MenuPlace, roomId: string): void {
	const room = findRoom(roomId);
	if (!room) return;
	menu.value = {
		key: `${roomId}:${Date.now()}`,
		x,
		y,
		label: room.roomName,
		items: roomActions(folder.value, permissions, room),
		run: (id) => onRoomAction(id as RoomActionId, roomId),
	};
}

function openMessageMenu({ x, y }: MenuPlace, id: string): void {
	const message = messages.value.find((one) => one._id === id);
	if (!message) return;
	menu.value = {
		key: `${id}:${Date.now()}`,
		x,
		y,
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
</style>
