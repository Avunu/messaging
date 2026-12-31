<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!--
	The conversation list beside the open conversation.

	Composes @advanced-chat/components' Chats and Chat instead of its AdvancedChat, because the
	reply box is ours (ChatFooter) and AdvancedChat has no place for one. What AdvancedChat does
	between the two, showing one of them at a time on a narrow screen, is done here.
-->
<template>
	<Layout class="chat-window" height="100%" :theme="theme">
		<div ref="panes" class="chat-panes">
			<Chats
				v-show="showList"
				:current-user="currentUser"
				:chats="chats"
				:chat="chat ?? undefined"
				:chat-actions="chatActions"
				:chats-loaded="chatsLoaded"
				:loading-chats="loadingChats"
				:show-add-chat="false"
				:is-mobile="narrow"
				custom-search-enabled
				@open-chat="openChat"
				@search-chat="$emit('search', $event)"
				@fetch-more-chats="$emit('fetch-more-chats')"
				@chat-action-handler="$emit('chat-action', $event.action.id, $event.chat.id)"
				@contextmenu="onChatContextMenu"
			>
				<template #chats-header><slot name="chats-header" /></template>
			</Chats>

			<div v-show="!narrow || !listOpen" class="chat-conversation" @contextmenu="onMessageContextMenu">
				<Chat
					:current-user="currentUser"
					:chat="chat"
					:messages="messages"
					:loading-messages="loadingMessages && !messages.length"
					:messages-loaded="messagesLoaded"
					:header-actions="chatActions"
					:message-actions="messageActions"
					:show-chat-list="listOpen"
					:is-mobile="narrow"
					:show-footer="false"
					:show-reaction-emojis="false"
					chat-info-enabled
					@toggle-chat-list="listOpen = !listOpen"
					@fetch-messages="$emit('fetch-messages')"
					@show-chat-info="chat && $emit('chat-action', 'openContact', chat.id)"
					@menu-action-handler="$emit('chat-action', $event.action.id, $event.chat.id)"
					@message-action-handler="$emit('message-action', $event.action.id, $event.message.id)"
					@open-failed-message="$emit('message-action', 'viewDetails', $event.id)"
					@open-file="$event.action === 'download' && $emit('download-file', $event.file.url)"
				/>
				<slot name="footer" />
			</div>
		</div>
	</Layout>
</template>

<script setup lang="ts">
import {
	Chat,
	Chats,
	Layout,
	type Action,
	type ChatModel,
	type MessageModel,
	type Theme,
	type UserReference,
} from "@advanced-chat/components";
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";

const props = defineProps<{
	currentUser: UserReference;
	chats: ChatModel[];
	chat: ChatModel | null;
	messages: MessageModel[];
	chatActions: Action[];
	messageActions: Action[];
	theme: Theme;
	loadingChats: boolean;
	chatsLoaded: boolean;
	loadingMessages: boolean;
	messagesLoaded: boolean;
}>();

const emit = defineEmits<{
	"open-chat": [id: string];
	search: [query: string];
	"fetch-more-chats": [];
	"fetch-messages": [];
	"chat-action": [action: string, id: string];
	"message-action": [action: string, id: string];
	"chat-menu": [event: MouseEvent, id: string];
	"message-menu": [event: MouseEvent, id: string];
	"download-file": [url: string];
}>();

/** The width, in pixels, at which AdvancedChat too shows one pane at a time. */
const NARROW = 768;

const panes = useTemplateRef<HTMLElement>("panes");
const narrow = ref(false);
const listOpen = ref(true);
const showList = computed(() => listOpen.value || !props.chat);

function openChat(chat: ChatModel): void {
	if (narrow.value) listOpen.value = false;
	emit("open-chat", chat.id);
}

/** A right-click on a link, an image or selected text keeps the browser's own menu. */
function wantsBrowserMenu(target: Element): boolean {
	return Boolean(target.closest("a, img, video, input")) || !document.getSelection()?.isCollapsed;
}

function onChatContextMenu(event: MouseEvent): void {
	const row = event.target instanceof Element && event.target.closest(".acc-room-item");
	if (!row) return;
	event.preventDefault();
	emit("chat-menu", event, row.id);
}

function onMessageContextMenu(event: MouseEvent): void {
	const { target } = event;
	const row = target instanceof Element && target.closest(".acc-chat-message");
	if (!row || wantsBrowserMenu(target)) return;
	// The component gives its rows no id, but renders one for each message, in order. A date or
	// new-messages divider is inside the row of the message it precedes.
	const rows = row.parentElement?.querySelectorAll(":scope > .acc-chat-message") ?? [];
	const message = props.messages[[...rows].indexOf(row)];
	if (!message) return;
	event.preventDefault();
	emit("message-menu", event, message.id);
}

const observer = new ResizeObserver(([entry]) => {
	const wasNarrow = narrow.value;
	narrow.value = entry.contentRect.width > 0 && entry.contentRect.width <= NARROW;
	if (narrow.value !== wasNarrow) listOpen.value = !narrow.value || !props.chat;
});
onMounted(() => panes.value && observer.observe(panes.value));
onBeforeUnmount(() => observer.disconnect());
</script>

<style>
.chat-window {
	flex: 1;
	min-height: 0;
}

.chat-panes {
	display: flex;
	height: 100%;
}

.chat-conversation {
	display: flex;
	flex: 1;
	flex-direction: column;
	min-width: 0;
}

/* The component sizes its conversation to its container; ours shares that with the reply box. */
.chat-conversation > .acc-col-messages {
	height: auto;
	min-height: 0;
}

/* Nobody's presence is known, so the dot would call everyone offline. */
.chat-window .acc-state-circle {
	display: none;
}
</style>
