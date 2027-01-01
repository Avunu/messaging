<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!--
	Who a new message goes to. Choosing an address or a number opens the conversation with it,
	which is the one there already is or an empty one.
-->
<template>
	<div class="new-chat" @keydown.esc.stop.prevent="$emit('close')">
		<div class="new-chat-header">
			<h3 class="new-chat-title">{{ __("New Message") }}</h3>
			<button
				type="button"
				class="chat-list-button"
				:title="__('Close')"
				:aria-label="__('Close')"
				@click="$emit('close')"
				v-html="icon('x')"
			/>
		</div>
		<label class="new-chat-to">
			<span class="new-chat-label">{{ __("To") }}</span>
			<input
				ref="input"
				v-model="text"
				type="text"
				class="new-chat-input"
				role="combobox"
				autocomplete="off"
				aria-autocomplete="list"
				aria-controls="new-chat-options"
				:aria-expanded="options.length > 0"
				:aria-activedescendant="options.length ? `new-chat-option-${active}` : undefined"
				:placeholder="__('Name, e-mail address or phone number')"
				@keydown="onKeydown"
			/>
		</label>
		<div id="new-chat-options" class="new-chat-options" role="listbox" :aria-label="__('Recipients')">
			<div
				v-for="(option, index) in options"
				:id="`new-chat-option-${index}`"
				:key="option.roomId"
				role="option"
				class="new-chat-option"
				:class="{ 'new-chat-option-active': index === active }"
				:aria-selected="index === active"
				@pointermove="active = index"
				@click="$emit('open', option.roomId)"
			>
				<span class="chat-emblem" :data-medium="option.medium" />
				<span class="new-chat-name">{{ option.name }}</span>
				<span class="new-chat-address">{{ option.detail }}</span>
			</div>
			<p v-if="text.trim() && !options.length && !searching" class="new-chat-none">
				{{ __("No contact matches. Type a whole e-mail address or phone number to write to it.") }}
			</p>
		</div>
	</div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef, watch } from "vue";
import { searchRecipients } from "./api";
import { channelLabel, typedRecipient } from "./channels";
import type { Recipient } from "./types";

// Globals of the desk, which a template does not see by itself.
const { __, frappe } = window;

const emit = defineEmits<{ open: [roomId: string]; close: [] }>();

const SEARCH_DELAY = 200;

const input = useTemplateRef<HTMLInputElement>("input");
const text = ref("");
const found = ref<Recipient[]>([]);
const searching = ref(false);
const active = ref(0);
const icon = (name: string): string => frappe.utils.icon(name, "sm");

interface Option {
	roomId: string;
	medium: string;
	name: string;
	detail: string;
}

const options = computed<Option[]>(() => {
	const contacts = found.value.map(({ roomId, medium, name, address }) => ({
		roomId,
		medium,
		name,
		detail: address,
	}));
	const typed = typedRecipient(text.value);
	// A contact's own address already offers what was typed.
	if (!typed || contacts.some(({ roomId }) => roomId.toLowerCase() === typed.roomId.toLowerCase())) {
		return contacts;
	}
	return [
		{
			roomId: typed.roomId,
			medium: typed.medium,
			name: typed.address,
			detail: __("New {0}", [channelLabel(typed.medium)]),
		},
		...contacts,
	];
});

let timer: ReturnType<typeof setTimeout> | undefined;
watch(text, (value) => {
	clearTimeout(timer);
	active.value = 0;
	const query = value.trim();
	searching.value = query !== "";
	if (!query) {
		found.value = [];
		return;
	}
	timer = setTimeout(async () => {
		try {
			const recipients = await searchRecipients(query);
			// A slower answer to what was typed before is dropped.
			if (query === text.value.trim()) found.value = recipients;
		} catch {
			// api.ts has logged it; a whole address can still be typed.
			if (query === text.value.trim()) found.value = [];
		} finally {
			if (query === text.value.trim()) searching.value = false;
		}
	}, SEARCH_DELAY);
});

function onKeydown(event: KeyboardEvent): void {
	const last = options.value.length - 1;
	if (event.key === "ArrowDown") active.value = active.value >= last ? 0 : active.value + 1;
	else if (event.key === "ArrowUp") active.value = active.value <= 0 ? Math.max(last, 0) : active.value - 1;
	else if (event.key === "Enter") {
		const option = options.value[active.value];
		if (option) emit("open", option.roomId);
	} else return;
	event.preventDefault();
	document.getElementById(`new-chat-option-${active.value}`)?.scrollIntoView({ block: "nearest" });
}

// On a narrow screen the pane is only shown once this update is through.
onMounted(async () => {
	await nextTick();
	input.value?.focus();
});
onBeforeUnmount(() => clearTimeout(timer));
</script>

<style>
.new-chat {
	display: flex;
	flex: 1;
	flex-direction: column;
	min-height: 0;
	background: var(--fg-color);
}

.new-chat-header {
	display: flex;
	flex: none;
	align-items: center;
	justify-content: space-between;
	padding: 12px 12px 8px 16px;
}

.new-chat-title {
	margin: 0;
	color: var(--text-color);
	font-size: var(--text-lg);
	font-weight: var(--weight-semibold);
}

.new-chat-to {
	display: flex;
	flex: none;
	align-items: center;
	gap: 8px;
	margin: 0;
	padding: 4px 16px;
	border-top: 1px solid var(--border-color);
	border-bottom: 1px solid var(--border-color);
}

.new-chat-label {
	color: var(--text-muted);
	font-size: var(--text-md);
}

.new-chat-input,
.new-chat-input:focus {
	flex: 1;
	min-width: 0;
	height: 36px;
	padding: 0;
	border: 0;
	outline: none;
	background: transparent;
	box-shadow: none;
	color: var(--text-color);
	font-size: var(--text-md);
}

.new-chat-options {
	flex: 1;
	min-height: 0;
	padding: 8px;
	overflow-y: auto;
}

.new-chat-option {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 8px;
	border-radius: var(--border-radius);
	color: var(--text-color);
	font-size: var(--text-md);
	cursor: pointer;
}

.new-chat-option-active {
	background: var(--fg-hover-color);
}

.new-chat-name,
.new-chat-address {
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}

.new-chat-address {
	color: var(--text-muted);
}

.new-chat-none {
	margin: 8px;
	color: var(--text-muted);
	font-size: var(--text-md);
}
</style>
