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
		<div ref="panes" class="chat-panes" @click.capture="onMenuButton">
			<div v-show="!narrow || showList" class="chat-rail-pane"><slot name="rail" /></div>
			<Chats
				v-show="showList"
				:current-user="currentUser"
				:chats="chats"
				:chat="chat ?? undefined"
				:chat-actions="MENU"
				:chats-loaded="chatsLoaded"
				:loading-chats="loadingChats"
				:is-mobile="narrow"
				custom-search-enabled
				@open-chat="openChat"
				@fetch-more-chats="$emit('fetch-more-chats')"
				@contextmenu="onChatContextMenu"
			>
				<template #chats-search><slot name="list-header" /></template>
			</Chats>

			<div
				v-show="!narrow || !showList"
				class="chat-conversation"
				:data-medium="chat?.id.split(':')[0]"
				@contextmenu="onMessageContextMenu"
			>
				<slot v-if="composing" name="compose" />
				<Chat
					v-show="!composing"
					:current-user="currentUser"
					:chat="chat"
					:messages="messages"
					:loading-messages="loadingMessages && !messages.length"
					:messages-loaded="messagesLoaded"
					:header-actions="MENU"
					:message-actions="MENU"
					:show-chat-list="listOpen"
					:is-mobile="narrow"
					:show-footer="false"
					:show-reaction-emojis="false"
					chat-info-enabled
					@toggle-chat-list="listOpen = !listOpen"
					@fetch-messages="$emit('fetch-messages')"
					@show-chat-info="chat && $emit('chat-action', 'openContact', chat.id)"
					@open-failed-message="$emit('message-action', 'viewDetails', $event.id)"
					@open-file="$event.action === 'download' && $emit('download-file', $event.file.url)"
				/>
				<slot v-if="!composing" name="footer" />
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
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from "vue";
import type { MenuPlace } from "./actions";

const props = defineProps<{
	currentUser: UserReference;
	chats: ChatModel[];
	chat: ChatModel | null;
	messages: MessageModel[];
	/** Whether the conversation gives way to choosing who a new message goes to. */
	composing: boolean;
	theme: Theme;
	loadingChats: boolean;
	chatsLoaded: boolean;
	loadingMessages: boolean;
	messagesLoaded: boolean;
}>();

const emit = defineEmits<{
	"open-chat": [id: string];
	"fetch-more-chats": [];
	"fetch-messages": [];
	"chat-action": [action: string, id: string];
	"message-action": [action: string, id: string];
	"chat-menu": [at: MenuPlace, id: string];
	"message-menu": [at: MenuPlace, id: string];
	"download-file": [url: string];
}>();

/** The width, in pixels, at which AdvancedChat too shows one pane at a time. */
const NARROW = 768;

const panes = useTemplateRef<HTMLElement>("panes");
const narrow = ref(false);
const listOpen = ref(true);
const showList = computed(() => listOpen.value || !(props.chat || props.composing));

/**
 * The component draws a menu button where it is given actions. Its own dropdowns stay closed: a
 * click on the button opens the chat's menu instead (onMenuButton), which fits itself to the
 * window. A message's dropdown has no height at all in 3.0.0-rc.3, as its `top` and `bottom` are
 * both set.
 */
const MENU: Action[] = [{ id: "menu", label: "" }];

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
	emit("chat-menu", { x: event.clientX, y: event.clientY }, row.id);
}

/**
 * The message an element is part of. The component gives its rows no id, but renders one for each
 * message, in order. A date or new-messages divider is inside the row of the message it precedes.
 */
function messageAt(element: Element): MessageModel | undefined {
	const row = element.closest(".acc-chat-message");
	const rows = row?.parentElement?.querySelectorAll(":scope > .acc-chat-message") ?? [];
	return row ? props.messages[[...rows].indexOf(row)] : undefined;
}

function onMessageContextMenu(event: MouseEvent): void {
	const { target } = event;
	if (!(target instanceof Element)) return;
	const message = messageAt(target);
	if (!message || wantsBrowserMenu(target)) return;
	event.preventDefault();
	emit("message-menu", { x: event.clientX, y: event.clientY }, message.id);
}

/** A click on one of the component's menu buttons opens the same menu a right-click does. */
function onMenuButton(event: MouseEvent): void {
	const button =
		event.target instanceof Element &&
		event.target.closest(".acc-list-room-options, .acc-room-options, .acc-message-options");
	if (!button) return;
	event.preventDefault();
	event.stopPropagation();

	const { left, bottom } = button.getBoundingClientRect();
	const at = { x: left, y: bottom + 4 };
	const message = messageAt(button);
	const row = button.closest(".acc-room-item");
	if (message) emit("message-menu", at, message.id);
	else if (row) emit("chat-menu", at, row.id);
	else if (props.chat) emit("chat-menu", at, props.chat.id);
}

watch(
	() => props.composing,
	() => {
		// Without a conversation the list shows anyway, until one that is still loading arrives.
		if (narrow.value) listOpen.value = false;
	},
);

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

.chat-rail-pane {
	display: flex;
	flex: none;
}

/* The component gives its list the whole width on a narrow screen; the rail has some of it. */
.chat-window .acc-rooms-container.acc-rooms-container-full {
	flex: 1 1 0;
	min-width: 0;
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

/*
 * The channel's emblem, on the avatars of the list and of the open conversation. Drawn from the
 * conversation's id, as the component passes no avatar slot on to its rows.
 */
.acc-room-item[id^="Email:"],
[data-medium="Email"] {
	--emblem-color: var(--blue-500);
	--emblem-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Crect x='2' y='4' width='20' height='16' rx='2'/%3E%3Cpath d='m22 7-10 6L2 7'/%3E%3C/svg%3E");
}

.acc-room-item[id^="SMS:"],
[data-medium="SMS"] {
	--emblem-color: var(--green-600);
	--emblem-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z'/%3E%3C/svg%3E");
}

.acc-room-item[id^="Phone:"],
[data-medium="Phone"] {
	--emblem-color: var(--orange-500);
	--emblem-icon: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8.1 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z'/%3E%3C/svg%3E");
}

.chat-emblem,
.chat-window .acc-avatar::after {
	flex: none;
	width: 20px;
	height: 20px;
	border-radius: 50%;
	background: var(--emblem-icon, none) center / 11px no-repeat var(--emblem-color, transparent);
}

.chat-window .acc-avatar {
	position: relative;
}

.chat-window .acc-avatar::after {
	position: absolute;
	right: -4px;
	bottom: -4px;
	box-sizing: border-box;
	border: 2px solid var(--card-bg);
	content: "";
}

/* Nobody's presence is known, so the dot would call everyone offline. */
.chat-window .acc-state-circle {
	display: none;
}
</style>
