<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!-- The channels at the foot of a phone's screen, where the standalone app has no rail. -->
<template>
	<div class="chat-tabs-wrapper">
		<button
			v-if="canCompose"
			type="button"
			class="chat-compose-button"
			:aria-label="__('New Message')"
			@click="$emit('compose')"
			v-html="icon('square-pen', 'md')"
		/>
		<nav class="chat-tabs" :aria-label="__('Channels')">
			<button
				v-for="tab in tabs"
				:key="tab.id"
				type="button"
				class="chat-tab"
				:class="{ 'chat-tab-active': medium === tab.id }"
				:aria-current="medium === tab.id ? 'true' : undefined"
				:aria-label="tab.count ? __('{0}, {1} unread', [tab.label, String(tab.count)]) : tab.label"
				@click="medium = tab.id"
			>
				<span class="chat-tab-icon">
					<span v-html="icon(tab.icon, 'md')" />
					<span v-if="tab.count" class="chat-rail-badge" aria-hidden="true">{{ badge(tab.count) }}</span>
				</span>
				{{ tab.label }}
			</button>
			<button type="button" class="chat-tab" @click="$emit('more')">
				<span class="chat-tab-icon" v-html="icon('ellipsis', 'md')" />
				{{ __("More") }}
			</button>
		</nav>
	</div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { badge, CHANNELS, totalUnread } from "./channels";
import { icon, type IconName } from "./icons";
import type { CommunicationMedium } from "./types";

// A global of the page, which a template does not see by itself.
const { __ } = window;

const props = defineProps<{
	unread: Partial<Record<CommunicationMedium, number>>;
	canCompose: boolean;
}>();
defineEmits<{ compose: []; more: [] }>();
const medium = defineModel<CommunicationMedium | "All">("medium", { required: true });

interface Tab {
	id: CommunicationMedium | "All";
	label: string;
	icon: IconName;
	count: number;
}

const tabs = computed<Tab[]>(() => [
	{ id: "All", label: __("All"), icon: "inbox", count: totalUnread(props.unread) },
	...CHANNELS.map(({ id, label, icon: name }) => ({ id, label, icon: name, count: props.unread[id] ?? 0 })),
]);
</script>

<style>
.chat-tabs-wrapper {
	position: relative;
	flex: none;
}

.chat-compose-button {
	position: absolute;
	inset-inline-end: 16px;
	bottom: calc(100% + 16px);
	z-index: 2;
	display: flex;
	align-items: center;
	justify-content: center;
	width: 52px;
	height: 52px;
	padding: 0;
	border: 0;
	border-radius: 16px;
	background: var(--primary);
	box-shadow: var(--shadow-lg);
	color: var(--neutral);
	cursor: pointer;
}

.chat-tabs {
	display: flex;
	padding: 4px 4px calc(4px + env(safe-area-inset-bottom));
	border-top: 1px solid var(--border-color);
	background: var(--card-bg);
}

.chat-tab {
	display: flex;
	flex: 1;
	flex-direction: column;
	align-items: center;
	gap: 2px;
	min-width: 0;
	padding: 6px 2px;
	border: 0;
	background: transparent;
	color: var(--text-muted);
	font-size: 11px;
	line-height: 1.3;
	cursor: pointer;
}

.chat-tab-active {
	color: var(--text-color);
	font-weight: var(--weight-semibold);
}

.chat-tab-icon {
	position: relative;
	display: flex;
	align-items: center;
	justify-content: center;
	width: 48px;
	height: 26px;
	border-radius: 13px;
}

.chat-tab-active .chat-tab-icon {
	background: var(--surface-gray-3, var(--gray-200));
}
</style>
