<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!-- The menu a right-click (or the menu key) opens at the pointer. -->
<template>
	<Teleport to="body">
		<!-- The app's styles are scoped under this class (postcss.config.mjs). -->
		<div class="messaging-chat-root">
			<div class="chat-menu-backdrop" @pointerdown="$emit('close')" @contextmenu.prevent="$emit('close')" />
			<div
				ref="menu"
				class="chat-menu"
				role="menu"
				tabindex="-1"
				:aria-label="label"
				:style="{ left: `${left}px`, top: `${top}px` }"
				@keydown="onKeydown"
				@contextmenu.prevent
			>
				<button
					v-for="item in items"
					:key="item.id"
					type="button"
					role="menuitem"
					tabindex="-1"
					class="chat-menu-item"
					:class="{ 'chat-menu-danger': item.danger }"
					@click="$emit('select', item)"
					@pointerenter="($event.currentTarget as HTMLElement).focus()"
				>
					<span class="chat-menu-icon" v-html="icon(item.menuIcon)" />
					{{ item.label }}
				</button>
			</div>
		</div>
	</Teleport>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, useTemplateRef } from "vue";
import type { MenuItem } from "./actions";

const props = defineProps<{ items: MenuItem[]; x: number; y: number; label: string }>();
const emit = defineEmits<{ select: [item: MenuItem]; close: [] }>();

/** The space kept between the menu and the window's edge, in pixels. */
const EDGE = 8;

const menu = useTemplateRef<HTMLElement>("menu");
const left = ref(props.x);
const top = ref(props.y);
const returnFocusTo = document.activeElement;

const icon = (name: string): string => frappe.utils.icon(name, "sm");
const close = (): void => emit("close");

function focusItem(step: 1 | -1 | "first" | "last"): void {
	const buttons = [...(menu.value?.querySelectorAll<HTMLElement>(".chat-menu-item") ?? [])];
	const last = buttons.length - 1;
	const at = buttons.indexOf(document.activeElement as HTMLElement);
	let next = 0;
	if (step === "last") next = last;
	else if (step !== "first") next = at + step > last ? 0 : at + step < 0 ? last : at + step;
	buttons[next]?.focus();
}

function onKeydown(event: KeyboardEvent): void {
	const steps: Record<string, 1 | -1 | "first" | "last"> = {
		ArrowDown: 1,
		ArrowUp: -1,
		Home: "first",
		End: "last",
	};
	const step = steps[event.key];
	if (step) focusItem(step);
	else if (event.key === "Escape" || event.key === "Tab") close();
	else return;
	event.preventDefault();
	// The desk has shortcuts of its own on these keys.
	event.stopPropagation();
}

onMounted(async () => {
	await nextTick();
	const box = menu.value?.getBoundingClientRect();
	if (!box) return;
	left.value = Math.max(EDGE, Math.min(props.x, window.innerWidth - box.width - EDGE));
	top.value = Math.max(EDGE, Math.min(props.y, window.innerHeight - box.height - EDGE));
	menu.value?.focus();
	window.addEventListener("resize", close);
});

onBeforeUnmount(() => {
	window.removeEventListener("resize", close);
	if (returnFocusTo instanceof HTMLElement) returnFocusTo.focus({ preventScroll: true });
});
</script>

<style>
.chat-menu-backdrop {
	position: fixed;
	inset: 0;
	z-index: 1060;
}

.chat-menu {
	position: fixed;
	z-index: 1061;
	min-width: 200px;
	padding: 4px;
	border: 1px solid var(--border-color);
	border-radius: var(--border-radius-md);
	background: var(--fg-color);
	box-shadow: var(--shadow-lg);
	outline: none;
}

.chat-menu-item {
	display: flex;
	align-items: center;
	gap: 8px;
	width: 100%;
	padding: 6px 8px;
	border: 0;
	border-radius: var(--border-radius);
	background: transparent;
	color: var(--text-color);
	font-size: var(--text-md);
	text-align: start;
	cursor: pointer;
	outline: none;
}

.chat-menu-item:focus {
	background: var(--fg-hover-color);
}

.chat-menu-icon {
	display: inline-flex;
	flex: none;
}

.chat-menu-danger {
	margin-top: 4px;
	color: var(--red-600);
}

.chat-menu-danger .icon {
	stroke: currentColor;
}
</style>
