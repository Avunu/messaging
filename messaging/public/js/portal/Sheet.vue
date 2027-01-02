<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!-- A dialog: at the foot of a phone's screen, in the middle of a wider one. -->
<template>
	<dialog
		ref="dialog"
		class="portal-sheet"
		:aria-label="label"
		@cancel.prevent="$emit('close')"
		@click.self="$emit('close')"
	>
		<div class="portal-sheet-body"><slot /></div>
	</dialog>
</template>

<script setup lang="ts">
import { onMounted, useTemplateRef } from "vue";

defineProps<{ label: string }>();
defineEmits<{ close: [] }>();

const dialog = useTemplateRef<HTMLDialogElement>("dialog");
onMounted(() => dialog.value?.showModal());
</script>

<style>
.portal-sheet {
	width: 100%;
	max-width: 420px;
	margin: auto;
	padding: 0;
	border: 0;
	border-radius: 16px;
	background: var(--fg-color);
	box-shadow: var(--shadow-lg);
	color: var(--text-color);
}

.portal-sheet::backdrop {
	background: rgb(0 0 0 / 45%);
}

.portal-sheet-body {
	padding: 16px;
}

@media (max-width: 640px) {
	.portal-sheet {
		max-width: none;
		margin: auto 0 0;
		border-radius: 16px 16px 0 0;
	}

	.portal-sheet-body {
		padding-bottom: calc(16px + env(safe-area-inset-bottom));
	}
}
</style>
