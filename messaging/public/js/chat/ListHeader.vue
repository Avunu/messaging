<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!-- What heads the conversation list: what it shows, and the unread filter, search and compose. -->
<template>
	<div class="chat-list-header">
		<div class="chat-list-bar">
			<button
				v-if="folderMenu"
				type="button"
				class="chat-list-title chat-list-folder"
				aria-haspopup="menu"
				@click="openFolders"
			>
				{{ title }}
				<span v-html="icon('chevron-down')" />
			</button>
			<h3 v-else class="chat-list-title">{{ title }}</h3>
			<button
				type="button"
				class="chat-list-button"
				:class="{ 'chat-list-button-on': unreadOnly }"
				:title="unreadOnly ? __('Show all conversations') : __('Show only unread')"
				:aria-label="__('Show only unread')"
				:aria-pressed="unreadOnly"
				@click="unreadOnly = !unreadOnly"
				v-html="icon('list-filter')"
			/>
			<button
				type="button"
				class="chat-list-button"
				:class="{ 'chat-list-button-on': searching }"
				:title="__('Search')"
				:aria-label="__('Search')"
				:aria-expanded="searching"
				@click="toggleSearch"
				v-html="icon('search')"
			/>
			<button
				v-if="canCompose"
				type="button"
				class="chat-list-button"
				:title="__('New Message')"
				:aria-label="__('New Message')"
				@click="$emit('compose')"
				v-html="icon('square-pen')"
			/>
		</div>
		<input
			v-if="searching"
			ref="input"
			v-model="search"
			type="search"
			class="chat-list-search"
			:placeholder="__('Search')"
			:aria-label="__('Search conversations')"
			@keydown.esc.stop.prevent="toggleSearch"
		/>
	</div>
</template>

<script setup lang="ts">
import { nextTick, ref, useTemplateRef } from "vue";
import type { MenuPlace } from "./actions";
import { icon } from "./icons";

// A global of the page, which a template does not see by itself.
const { __ } = window;

defineProps<{
	title: string;
	canCompose: boolean;
	/** Whether the title opens the folders, where no rail shows them. */
	folderMenu: boolean;
}>();
const emit = defineEmits<{ compose: []; folders: [at: MenuPlace] }>();
const search = defineModel<string>("search", { required: true });
const unreadOnly = defineModel<boolean>("unreadOnly", { required: true });

const input = useTemplateRef<HTMLInputElement>("input");
const searching = ref(Boolean(search.value));

function openFolders(event: MouseEvent): void {
	const { left, bottom } = (event.currentTarget as HTMLElement).getBoundingClientRect();
	emit("folders", { x: left, y: bottom + 4 });
}

/** Closing the search clears it, so the list never hides conversations without saying why. */
async function toggleSearch(): Promise<void> {
	searching.value = !searching.value;
	if (!searching.value) {
		search.value = "";
		return;
	}
	await nextTick();
	input.value?.focus();
}
</script>

<style>
.chat-list-header {
	flex: none;
	padding: 12px 12px 8px 16px;
}

.chat-list-bar {
	display: flex;
	align-items: center;
	gap: 4px;
	height: 32px;
}

.chat-list-title {
	flex: 1;
	margin: 0;
	overflow: hidden;
	color: var(--text-color);
	font-size: var(--text-lg);
	font-weight: var(--weight-semibold);
	text-overflow: ellipsis;
	white-space: nowrap;
}

.chat-list-folder {
	display: flex;
	align-items: center;
	gap: 4px;
	padding: 0;
	border: 0;
	background: transparent;
	text-align: start;
	cursor: pointer;
}

.chat-list-button {
	display: inline-flex;
	flex: none;
	align-items: center;
	justify-content: center;
	width: 32px;
	height: 32px;
	padding: 0;
	border: 0;
	border-radius: var(--border-radius);
	background: transparent;
	cursor: pointer;
}

.chat-list-button:hover {
	background: var(--fg-hover-color);
}

.chat-list-button-on,
.chat-list-button-on:hover {
	background: var(--surface-gray-3, var(--gray-200));
}

.chat-list-search {
	width: 100%;
	height: 32px;
	margin-top: 8px;
	padding: 0 10px;
	border: 1px solid var(--border-color);
	border-radius: var(--border-radius);
	background: var(--control-bg);
	color: var(--text-color);
	font-size: var(--text-md);
}
</style>
