<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<template>
	<div class="chat-container">
		<ChatWindow
			v-if="currentUser"
			:current-user="{ id: currentUser._id }"
			:chats="chats"
			:chat="currentRoom && toChat(currentRoom)"
			:openings="openings"
			:messages="chatMessages"
			:composing="composing"
			:theme="{ base: isDark ? 'dark' : 'light', overrides: deskStyles }"
			:loading-chats="loadingRooms"
			:chats-loaded="roomsLoaded"
			:loading-messages="loadingMessages"
			:messages-loaded="messagesLoaded"
			v-model:conversation-shown="conversationShown"
			:tabs="page.standalone"
			@close-compose="composing = false"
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
				<ChannelRail
					v-model:folder="folder"
					v-model:medium="medium"
					:unread="unreadCounts"
					:has-more="page.standalone"
					@more="$emit('more')"
				/>
			</template>
			<template #tabs>
				<TabBar
					v-model:medium="medium"
					:unread="unreadCounts"
					:can-compose="permissions.create"
					@compose="composing = true"
					@more="$emit('more')"
				/>
			</template>
			<template #list-header="{ withTabs }">
				<ListHeader
					v-model:search="search"
					v-model:unread-only="unreadOnly"
					:title="withTabs ? folderLabel(folder) : listTitle"
					:can-compose="permissions.create && !withTabs"
					:folder-menu="withTabs"
					@folders="openFolderMenu"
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
import { channelLabel, folderLabel, FOLDERS, replySubject, startsThread } from "./channels";
import ChannelRail from "./ChannelRail.vue";
import ChatFooter from "./ChatFooter.vue";
import ChatWindow from "./ChatWindow.vue";
import ContextMenu from "./ContextMenu.vue";
import { host } from "./host";
import ListHeader from "./ListHeader.vue";
import NewChat from "./NewChat.vue";
import { composing, requestedRoom, takeRoomFromUrl } from "./requestedRoom";
import TabBar from "./TabBar.vue";
import { deskStyles } from "./theme";
import type { ActionResponse, PopOutEvent, ReplyMessage, Room, RoomFolder, SendMessageEvent } from "./types";
import { useChat } from "./useChat";

// A global of the page, which a template does not see by itself.
const { __ } = window;

/** The page's own menu was asked for, which only the standalone app has. */
defineEmits<{ more: [] }>();

const page = host();

const {
	currentUser,
	rooms,
	currentRoom,
	messages,
	conversationShown,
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

const permissions: ChatPermissions = page.permissions;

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

const openings = ref(0);

function onOpenRoom(roomId: string): void {
	openings.value++;
	// A reply answers a message of the conversation it was started in.
	if (roomId !== currentRoom.value?.roomId) replyTo.value = null;
	composing.value = false;
	openRoom(roomId);
}

/** Shows a document beside the chat, or on its own where there is no room for that. */
async function showDocument(doctype: string, name: string): Promise<void> {
	if (page.previewDocument) await page.previewDocument(doctype, name);
	else page.openDocument(doctype, name);
}

/** Shows who a conversation is with, or offers to add them. */
async function onOpenContact(room: Room): Promise<void> {
	if (room.contactName) {
		await showDocument("Contact", room.contactName);
	} else if (permissions.createContact) {
		await page.createContact(room, async (name) => {
			await refreshRoom(room.roomId);
			await page.previewDocument?.("Contact", name);
		});
	}
}

/** Open the conversation a notification asks for, once there is a user to open it as. */
watch([requestedRoom, currentUser], ([roomId, user]) => {
	if (!roomId || !user) return;
	requestedRoom.value = null;
	onOpenRoom(roomId);
});

/** Runs an action and says how it went. The host has shown the server's own errors. */
async function report(action: Promise<ActionResponse>, done: string): Promise<void> {
	try {
		const result = await action;
		if (result.success) page.notify(done, "success");
		else page.notify(result.error || __("That did not work"), "error");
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
		if (move.question && !(await page.confirm(move.question))) return;
		await report(moveRoom(move.endpoint, roomId), move.done);
	} else if (action === "openContact") {
		const room = findRoom(roomId);
		if (room) await onOpenContact(room);
	} else if (action === "markRead") {
		try {
			await markRead(roomId);
		} catch {
			// api.ts has logged it.
		}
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
		opened = Boolean(
			await page.openEmailDialog?.({
				recipients: room.roomId.slice(room.roomId.indexOf(":") + 1),
				subject: draft.subject,
				content: draft.content,
				files: draft.files,
				answers: newThread ? undefined : answered.value?._id,
			}),
		);
	} catch (error) {
		console.error("Failed to open the e-mail dialog:", error);
	}
	if (!opened) {
		page.notify(__("The e-mail dialog did not open"), "error");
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
		case "retry":
			await page.outbox?.retry(id);
			break;
		case "discard":
			if (await page.confirm(__("Discard this message? It has not been sent."))) {
				await page.outbox?.discard(id);
			}
			break;
		case "reply":
			replyTo.value = {
				_id: message._id,
				content: message.content ?? "",
				senderId: message.senderId,
				username: message.username,
			};
			break;
		case "copy":
			page.copy(plainText(message.content ?? ""));
			break;
		case "viewDetails":
			// The mark of a message that failed to send opens this.
			if (message.queued) page.notify(message.error || __("This message is waiting to be sent"), "info");
			else await showDocument("Communication", id);
			break;
		case "openCommunication":
			page.openDocument("Communication", id);
			break;
		case "delete":
			if (!(await page.confirm(__("Delete this message?")))) return;
			await report(removeMessage(id), __("Message deleted"));
			if (replyTo.value?._id === id) replyTo.value = null;
			break;
	}
}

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
		items: messageActions(permissions, message, Boolean(page.previewDocument)),
		run: (action) => onMessageAction(action as MessageActionId, id),
	};
}

function openFolderMenu({ x, y }: MenuPlace): void {
	menu.value = {
		key: `folders:${Date.now()}`,
		x,
		y,
		label: __("Folders"),
		items: FOLDERS.map(({ id, label, icon }) => ({ id, label, menuIcon: icon })),
		// Whole, as the rail opens it.
		run: (id) => {
			folder.value = id as RoomFolder;
			medium.value = "All";
		},
	};
}

function onMenuSelect(item: MenuItem): void {
	const run = menu.value?.run;
	menu.value = null;
	run?.(item.id);
}

// ---------------------------------------------------------------------------
// The page's theme
// ---------------------------------------------------------------------------

/** The page writes the theme in effect, "automatic" resolved, to data-theme. */
const isDark = ref(false);
const updateTheme = (): void => {
	isDark.value = document.documentElement.getAttribute("data-theme") === "dark";
};
const themeObserver = new MutationObserver(updateTheme);

onMounted(() => {
	updateTheme();
	themeObserver.observe(document.documentElement, { attributeFilter: ["data-theme"] });
	takeRoomFromUrl();
	window.addEventListener("hashchange", takeRoomFromUrl);
	initialize();
});
onBeforeUnmount(() => {
	themeObserver.disconnect();
	window.removeEventListener("hashchange", takeRoomFromUrl);
});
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
