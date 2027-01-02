<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!-- Adds the person of a conversation to the contacts. The desk has quick entry for this. -->
<template>
	<Sheet :label="__('Create Contact')" @close="$emit('close')">
		<form class="portal-form" @submit.prevent="save">
			<h2>{{ __("Create Contact") }}</h2>
			<label>
				{{ __("First Name") }}
				<input v-model.trim="firstName" type="text" autocomplete="off" required />
			</label>
			<label>
				{{ __("Last Name") }}
				<input v-model.trim="lastName" type="text" autocomplete="off" />
			</label>
			<label>
				{{ addressLabel(room) }}
				<input :value="address" type="text" readonly />
			</label>
			<div class="portal-actions">
				<button type="button" class="portal-button" @click="$emit('close')">{{ __("Cancel") }}</button>
				<button type="submit" class="portal-button portal-button-primary" :disabled="saving">
					{{ __("Save") }}
				</button>
			</div>
		</form>
	</Sheet>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { host } from "../chat/host";
import type { Room } from "../chat/types";
import { addressLabel } from "./host";
import Sheet from "./Sheet.vue";

// A global of the page, which a template does not see by itself.
const { __ } = window;

const props = defineProps<{ room: Room }>();
const emit = defineEmits<{ created: [name: string]; close: [] }>();

const address = props.room.emailId || props.room.phoneNo || "";
// Without a contact a conversation is named after its sender, or else after the address.
const isNamed = props.room.roomName !== address && !props.room.roomName.includes("@");
const [first = "", ...rest] = isNamed ? props.room.roomName.split(" ") : [];
const firstName = ref(first);
const lastName = ref(rest.join(" "));
const saving = ref(false);

async function save(): Promise<void> {
	const { emailId, phoneNo } = props.room;
	saving.value = true;
	try {
		const doc = {
			doctype: "Contact",
			first_name: firstName.value,
			last_name: lastName.value,
			email_ids: emailId ? [{ email_id: emailId, is_primary: 1 }] : [],
			phone_nos: phoneNo ? [{ phone: phoneNo, is_primary_phone: 1, is_primary_mobile_no: 1 }] : [],
		};
		const saved = await host().call<{ name: string }>("frappe.client.insert", { doc });
		emit("created", saved.name);
	} catch {
		// The host has shown why.
	} finally {
		saving.value = false;
	}
}
</script>

<style>
.portal-form h2 {
	margin: 0 0 16px;
	font-size: var(--text-xl);
	font-weight: var(--weight-semibold);
}

.portal-form label {
	display: block;
	margin-bottom: 12px;
	color: var(--text-muted);
	font-size: var(--text-sm);
}

.portal-form input {
	display: block;
	width: 100%;
	height: 40px;
	margin-top: 4px;
	padding: 0 12px;
	border: 1px solid var(--border-color);
	border-radius: var(--border-radius);
	background: var(--control-bg);
	color: var(--text-color);
}
</style>
