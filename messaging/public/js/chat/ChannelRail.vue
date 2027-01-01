<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!-- The folders and channels, down the left side. Icons only, each named in its tooltip. -->
<template>
	<nav class="chat-rail" :aria-label="__('Folders and channels')">
		<button
			v-for="item in FOLDERS"
			:key="item.id"
			type="button"
			class="chat-rail-button"
			:class="{ 'chat-rail-active': folder === item.id }"
			:title="item.label"
			:aria-label="withCount(item.label, folderCount(item.id))"
			:aria-current="folder === item.id ? 'true' : undefined"
			@click="openFolder(item.id)"
		>
			<span class="chat-rail-icon" v-html="icon(item.icon)" />
			<span v-if="folderCount(item.id)" class="chat-rail-badge" aria-hidden="true">{{
				badge(folderCount(item.id))
			}}</span>
		</button>

		<hr class="chat-rail-divider" />

		<button
			v-for="item in CHANNELS"
			:key="item.id"
			type="button"
			class="chat-rail-button"
			:class="{ 'chat-rail-active': medium === item.id }"
			:title="item.label"
			:aria-label="withCount(item.label, unread[item.id] ?? 0)"
			:aria-pressed="medium === item.id"
			@click="medium = medium === item.id ? 'All' : item.id"
		>
			<span class="chat-rail-icon" v-html="icon(item.icon)" />
			<span v-if="unread[item.id]" class="chat-rail-badge" aria-hidden="true">{{
				badge(unread[item.id])
			}}</span>
		</button>
	</nav>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { CHANNELS, FOLDERS } from "./channels";
import type { CommunicationMedium, RoomFolder } from "./types";

// Globals of the desk, which a template does not see by itself.
const { __, frappe } = window;

const props = defineProps<{
	/** The unread messages of each medium, archived and spam ones left out. */
	unread: Partial<Record<CommunicationMedium, number>>;
}>();
const folder = defineModel<RoomFolder>("folder", { required: true });
const medium = defineModel<CommunicationMedium | "All">("medium", { required: true });

const total = computed(() => Object.values(props.unread).reduce((sum, count) => sum + (count ?? 0), 0));
const folderCount = (id: RoomFolder): number => (id === "Inbox" ? total.value : 0);
const badge = (count = 0): string => (count > 99 ? "99+" : String(count));
const withCount = (label: string, count: number): string =>
	count ? __("{0}, {1} unread", [label, String(count)]) : label;
const icon = (name: string): string => frappe.utils.icon(name, "md");

/** A folder opens whole; a channel then narrows it. */
function openFolder(id: RoomFolder): void {
	folder.value = id;
	medium.value = "All";
}
</script>

<style>
.chat-rail {
	display: flex;
	flex: none;
	flex-direction: column;
	align-items: center;
	gap: 6px;
	width: 56px;
	padding: 12px 0;
	overflow-y: auto;
	border-right: 1px solid var(--border-color);
	background: var(--card-bg);
}

.chat-rail-button {
	position: relative;
	display: flex;
	flex: none;
	align-items: center;
	justify-content: center;
	width: 40px;
	height: 40px;
	padding: 0;
	border: 0;
	border-radius: var(--border-radius-md);
	background: transparent;
	cursor: pointer;
}

.chat-rail-button:hover {
	background: var(--fg-hover-color);
}

.chat-rail-active,
.chat-rail-active:hover {
	background: var(--surface-gray-3, var(--gray-200));
}

.chat-rail-icon {
	display: inline-flex;
}

.chat-rail-badge {
	position: absolute;
	top: 0;
	right: 0;
	min-width: 16px;
	height: 16px;
	padding: 0 4px;
	border-radius: 8px;
	background: var(--blue-600);
	color: #fff;
	font-size: 10px;
	font-weight: var(--weight-semibold);
	line-height: 16px;
	text-align: center;
}

.chat-rail-divider {
	width: 24px;
	margin: 4px 0;
	border: 0;
	border-top: 1px solid var(--border-color);
}
</style>
