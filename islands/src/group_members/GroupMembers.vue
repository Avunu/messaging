<!-- Copyright (c) 2026, Avunu LLC and contributors -->
<!-- For license information, please see license.txt -->

<!--
	Who is in an Email Group or a Messaging Group, and the ways to change it.

	Each change goes to the server at once and the page is read again, so it shows what is stored.
-->
<script setup lang="ts">
import { Badge, Button } from "frappe-ui";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import {
	api as serverApi,
	type Change,
	type Group,
	type GroupApi,
	type GroupDoctype,
	type Member,
	type MembersPage,
	type MemberStatus,
} from "./api.ts";

const props = withDefaults(
	defineProps<{
		doctype: GroupDoctype;
		name: string;
		/** Changes when the form's document was saved or loaded again. */
		revision?: string;
		readOnly?: boolean;
		/** The form has changes to save first: this editor changes the same document. */
		locked?: boolean;
		onChanged?: (change: Change) => void;
		api?: GroupApi;
	}>(),
	{ revision: "", onChanged: undefined, api: () => serverApi },
);

const { __ } = window;
const PAGE = 20;
const TYPING_PAUSE = 250;
const STATUSES: { value: MemberStatus; label: string }[] = [
	{ value: "All", label: __("All") },
	{ value: "Subscribed", label: __("Subscribed") },
	{ value: "Unsubscribed", label: __("Unsubscribed") },
];

const page = ref<MembersPage | null>(null);
const search = ref("");
const status = ref<MemberStatus>("All");
const start = ref(0);
const selected = ref(new Set<string>());
const busy = ref(false);
const failed = ref(false);

const group = computed<Group>(() => ({ doctype: props.doctype, name: props.name }));
const isEmailGroup = computed(() => props.doctype === "Email Group");
const canEdit = computed(() => !props.readOnly && !props.locked);
const members = computed(() => page.value?.members ?? []);
const allSelected = computed(
	() => members.value.length > 0 && members.value.every((member) => selected.value.has(member.id)),
);
const chosen = computed(() => members.value.filter((member) => selected.value.has(member.id)));
const range = computed(() => {
	const count = page.value?.matching ?? 0;
	return count ? __("{0} to {1} of {2}", [start.value + 1, start.value + members.value.length, count]) : "";
});

// ------------------------------------------------------------------ reading

let latest = 0;

async function load(): Promise<void> {
	const request = ++latest;
	try {
		const answer = await props.api.members(group.value, {
			search: search.value,
			status: status.value,
			start: start.value,
			page_length: PAGE,
		});
		// Another group may be on the form by now, or a later question asked.
		if (request !== latest) return;
		// The last member of the last page was removed.
		if (!answer.members.length && start.value && answer.matching) {
			start.value = Math.floor((answer.matching - 1) / PAGE) * PAGE;
			await load();
			return;
		}
		page.value = answer;
		failed.value = false;
		selected.value = new Set();
	} catch {
		if (request === latest) failed.value = true;
	}
}

let searchTimer: ReturnType<typeof setTimeout> | undefined;
watch(search, () => {
	clearTimeout(searchTimer);
	searchTimer = setTimeout(() => {
		start.value = 0;
		load();
	}, TYPING_PAUSE);
});

function show(next: MemberStatus): void {
	status.value = next;
	start.value = 0;
	load();
}

function turnTo(next: number): void {
	start.value = next;
	load();
}

// ----------------------------------------------------------------- changing

function say(message: string, indicator: string): void {
	frappe.show_alert({ message, indicator });
}

async function change(work: () => Promise<Change>, done: (result: Change) => string): Promise<Change | null> {
	if (busy.value || !canEdit.value) return null;
	busy.value = true;
	try {
		const result = await work();
		if (result.changed) say(done(result), "green");
		await load();
		props.onChanged?.(result);
		return result;
	} catch {
		// The desk has shown the server's message.
		return null;
	} finally {
		busy.value = false;
	}
}

function toggle(id: string): void {
	const next = new Set(selected.value);
	if (!next.delete(id)) next.add(id);
	selected.value = next;
}

function toggleAll(): void {
	selected.value = allSelected.value ? new Set() : new Set(members.value.map((member) => member.id));
}

const idsOf = (some: Member[]): string[] => some.map((member) => member.id);

function remove(some: Member[]): void {
	const question =
		some.length === 1
			? __("Remove {0} from this group?", [frappe.utils.escape_html(some[0].title)])
			: __("Remove {0} members from this group?", [some.length]);
	frappe.confirm(question, () => {
		change(
			() => props.api.remove(group.value, idsOf(some)),
			(result) => __("{0} removed", [result.changed]),
		);
	});
}

function setUnsubscribed(some: Member[], unsubscribed: boolean): void {
	change(
		() => props.api.setUnsubscribed(group.value, idsOf(some), unsubscribed),
		(result) =>
			unsubscribed ? __("{0} unsubscribed", [result.changed]) : __("{0} subscribed again", [result.changed]),
	);
}

// ------------------------------------------------------------------- adding

const adding = ref<"contacts" | "paste" | null>(null);
const contactSearch = ref("");
const contacts = ref<Member[]>([]);
const contactsFor = ref("");
const pasted = ref("");
const unknown = ref<string[]>([]);

let contactTimer: ReturnType<typeof setTimeout> | undefined;
let latestContacts = 0;
watch(contactSearch, () => {
	clearTimeout(contactTimer);
	contactTimer = setTimeout(findContacts, TYPING_PAUSE);
});

async function findContacts(): Promise<void> {
	const request = ++latestContacts;
	const txt = contactSearch.value.trim();
	const found = txt ? await props.api.contacts(group.value, txt).catch(() => []) : [];
	if (request !== latestContacts) return;
	contacts.value = found;
	contactsFor.value = txt;
}

function openAdding(kind: "contacts" | "paste"): void {
	const reopen = adding.value !== kind;
	closeAdding();
	if (reopen) adding.value = kind;
}

function closeAdding(): void {
	adding.value = null;
	contactSearch.value = "";
	contacts.value = [];
	contactsFor.value = "";
	pasted.value = "";
	unknown.value = [];
}

const added = (result: Change): string => __("{0} added", [result.changed]);

async function addContact(contact: Member): Promise<void> {
	const result = await change(() => props.api.add(group.value, { contacts: [contact.id] }), added);
	if (result) contacts.value = contacts.value.filter((one) => one.id !== contact.id);
}

async function addPasted(): Promise<void> {
	const result = await change(() => props.api.add(group.value, { emails: pasted.value }), added);
	if (!result) return;
	if (!result.changed && result.skipped) say(__("Already in this group"), "blue");
	unknown.value = result.unknown;
	// What was not recognised stays, to be corrected.
	pasted.value = result.unknown.join("\n");
	if (!result.unknown.length) closeAdding();
}

const focusOnMount = { mounted: (el: HTMLElement) => el.focus() };
const vFocus = focusOnMount;

const openContact = (name: string) => frappe.set_route("Form", "Contact", name);
const openLinkedGroup = (): void => {
	if (!page.value?.linked_group) return;
	frappe.set_route("Form", isEmailGroup.value ? "Messaging Group" : "Email Group", page.value.linked_group);
};

// The island stays mounted when the form shows another group. Runs at once, so it follows all it resets.
watch(
	() => [props.doctype, props.name],
	() => {
		page.value = null;
		search.value = "";
		status.value = "All";
		start.value = 0;
		closeAdding();
		load();
	},
	{ immediate: true },
);
watch(
	() => props.revision,
	() => load(),
);

onBeforeUnmount(() => {
	clearTimeout(searchTimer);
	clearTimeout(contactTimer);
	latest++;
	latestContacts++;
});

const INPUT =
	"h-7 rounded-4 border border-outline-gray-2 bg-surface-base px-2 text-base text-ink-gray-8 placeholder-ink-gray-4 focus:border-outline-gray-4 focus:outline-none";
</script>

<template>
	<section class="flex flex-col gap-3 text-base text-ink-gray-8" :aria-busy="busy">
		<header class="flex flex-wrap items-center gap-2">
			<h3 class="text-lg font-semibold text-ink-gray-9">{{ __("Members") }}</h3>
			<Badge v-if="page" data-test="total" :label="String(page.total)" />
			<Badge v-if="page?.unsubscribed" theme="amber" :label="__('{0} unsubscribed', [page.unsubscribed])" />
			<div v-if="!readOnly" class="ml-auto flex gap-2">
				<Button
					data-test="add-contacts"
					icon-left="lucide-user-plus"
					:label="__('Add Contacts')"
					:disabled="!canEdit"
					:aria-expanded="adding === 'contacts'"
					@click="openAdding('contacts')"
				/>
				<Button
					data-test="paste"
					icon-left="lucide-clipboard-list"
					:label="__('Paste Addresses')"
					:disabled="!canEdit"
					:aria-expanded="adding === 'paste'"
					@click="openAdding('paste')"
				/>
			</div>
		</header>

		<p v-if="locked && !readOnly" data-test="locked" class="text-sm text-ink-gray-6">
			{{ __("Save the form to change its members.") }}
		</p>
		<p v-if="page?.linked_group" class="text-sm text-ink-gray-6">
			{{
				isEmailGroup
					? __("The members of this Messaging Group are added here when it is saved:")
					: __(
							"Members with an address are also added to this Email Group, and stay in it when removed here:",
						)
			}}
			<button type="button" class="font-medium underline" @click="openLinkedGroup">
				{{ page.linked_group }}
			</button>
		</p>

		<div v-if="adding && canEdit" class="rounded-8 border border-outline-gray-2 p-3">
			<template v-if="adding === 'contacts'">
				<input
					v-model="contactSearch"
					v-focus
					type="search"
					data-test="contact-search"
					class="w-full"
					:class="INPUT"
					:placeholder="__('Search contacts by name, address, number or company')"
					:aria-label="__('Search contacts')"
				/>
				<ul v-if="contacts.length" class="mt-2 max-h-64 divide-y divide-outline-gray-1 overflow-y-auto">
					<li v-for="contact in contacts" :key="contact.id" class="flex items-center gap-3 py-1.5">
						<div class="min-w-0 flex-1">
							<div class="truncate font-medium">{{ contact.title }}</div>
							<div class="truncate text-sm text-ink-gray-5">
								{{ [contact.email, contact.phone].filter(Boolean).join(" · ") }}
							</div>
						</div>
						<Badge v-if="contact.unsubscribed" theme="amber" :label="__('Unsubscribed')" />
						<Button
							data-test="add-contact"
							:label="__('Add')"
							:disabled="busy"
							@click="addContact(contact)"
						/>
					</li>
				</ul>
				<p v-else-if="contactsFor" class="mt-2 text-sm text-ink-gray-5">
					{{ __("No other contact matches {0}", [contactsFor]) }}
				</p>
			</template>

			<form v-else class="flex flex-col gap-2" @submit.prevent="addPasted">
				<textarea
					v-model="pasted"
					v-focus
					rows="4"
					data-test="pasted"
					class="w-full rounded-4 border border-outline-gray-2 bg-surface-base p-2 text-base text-ink-gray-8 placeholder-ink-gray-4 focus:border-outline-gray-4 focus:outline-none"
					:placeholder="__('ann@example.com, Bob <bob@example.com>')"
					:aria-label="__('E-mail addresses')"
				/>
				<p v-if="unknown.length" data-test="unknown" class="text-sm text-ink-red-6">
					{{
						isEmailGroup
							? __("Not an e-mail address: {0} left above", [unknown.length])
							: __("Not the address of a contact: {0} left above", [unknown.length])
					}}
				</p>
				<div class="flex justify-end gap-2">
					<Button :label="__('Cancel')" @click="closeAdding" />
					<Button
						type="submit"
						variant="solid"
						data-test="add-pasted"
						:label="__('Add')"
						:loading="busy"
						:disabled="!pasted.trim()"
					/>
				</div>
			</form>
		</div>

		<div class="flex flex-wrap items-center gap-2">
			<input
				v-model="search"
				type="search"
				data-test="search"
				class="w-56"
				:class="INPUT"
				:placeholder="__('Search members')"
				:aria-label="__('Search members')"
			/>
			<div class="flex rounded-4 bg-surface-gray-2 p-0.5" role="group" :aria-label="__('Status')">
				<button
					v-for="option in STATUSES"
					:key="option.value"
					type="button"
					class="rounded-4 px-2 py-1 text-sm"
					:class="status === option.value ? 'bg-surface-base text-ink-gray-9 shadow-sm' : 'text-ink-gray-6'"
					:aria-pressed="status === option.value"
					@click="show(option.value)"
				>
					{{ option.label }}
				</button>
			</div>
			<div v-if="chosen.length && canEdit" class="ml-auto flex items-center gap-2" data-test="bulk">
				<span class="text-sm text-ink-gray-6">{{ __("{0} selected", [chosen.length]) }}</span>
				<template v-if="isEmailGroup">
					<Button :label="__('Subscribe')" :disabled="busy" @click="setUnsubscribed(chosen, false)" />
					<Button :label="__('Unsubscribe')" :disabled="busy" @click="setUnsubscribed(chosen, true)" />
				</template>
				<Button
					theme="red"
					data-test="remove-selected"
					:label="__('Remove')"
					:disabled="busy"
					@click="remove(chosen)"
				/>
			</div>
		</div>

		<div class="overflow-x-auto rounded-8 border border-outline-gray-2">
			<table class="w-full text-left">
				<thead class="bg-surface-gray-1 text-sm text-ink-gray-6">
					<tr>
						<th v-if="canEdit" class="w-8 px-3 py-2">
							<input
								type="checkbox"
								:checked="allSelected"
								:disabled="!members.length"
								:aria-label="__('Select all on this page')"
								@change="toggleAll"
							/>
						</th>
						<th class="px-3 py-2 font-medium">{{ __("Name") }}</th>
						<th class="px-3 py-2 font-medium">{{ __("E-mail") }}</th>
						<th class="px-3 py-2 font-medium">{{ __("Mobile") }}</th>
						<th class="px-3 py-2 font-medium">{{ __("Status") }}</th>
						<th v-if="canEdit" class="w-10 px-3 py-2"></th>
					</tr>
				</thead>
				<tbody class="divide-y divide-outline-gray-1">
					<tr v-for="member in members" :key="member.id" data-test="member" class="hover:bg-surface-gray-1">
						<td v-if="canEdit" class="px-3 py-2">
							<input
								type="checkbox"
								:checked="selected.has(member.id)"
								:aria-label="__('Select {0}', [member.title])"
								@change="toggle(member.id)"
							/>
						</td>
						<td class="px-3 py-2">
							<button
								v-if="member.contact"
								type="button"
								class="text-left font-medium hover:underline"
								@click="openContact(member.contact)"
							>
								{{ member.title }}
							</button>
							<span v-else class="text-ink-gray-5">{{ __("No contact") }}</span>
						</td>
						<td class="px-3 py-2">{{ member.email }}</td>
						<td class="whitespace-nowrap px-3 py-2">{{ member.phone }}</td>
						<td class="px-3 py-2">
							<button
								v-if="isEmailGroup && canEdit"
								type="button"
								data-test="status"
								:disabled="busy"
								:title="member.unsubscribed ? __('Subscribe again') : __('Unsubscribe')"
								@click="setUnsubscribed([member], !member.unsubscribed)"
							>
								<Badge
									:theme="member.unsubscribed ? 'amber' : 'green'"
									:label="member.unsubscribed ? __('Unsubscribed') : __('Subscribed')"
								/>
							</button>
							<Badge
								v-else
								:theme="member.unsubscribed ? 'amber' : 'green'"
								:label="member.unsubscribed ? __('Unsubscribed') : __('Subscribed')"
							/>
						</td>
						<td v-if="canEdit" class="px-3 py-2 text-right">
							<Button
								variant="ghost"
								icon="lucide-x"
								data-test="remove"
								:label="__('Remove {0}', [member.title])"
								:disabled="busy"
								@click="remove([member])"
							/>
						</td>
					</tr>
					<tr v-if="!members.length">
						<td colspan="6" class="px-3 py-8 text-center text-ink-gray-5" data-test="empty">
							<template v-if="failed">
								{{ __("The members could not be loaded.") }}
								<button type="button" class="font-medium underline" @click="load">
									{{ __("Try again") }}
								</button>
							</template>
							<template v-else-if="!page">{{ __("Loading...") }}</template>
							<template v-else-if="page.total">{{ __("No member matches.") }}</template>
							<template v-else>{{ __("This group has no members yet.") }}</template>
						</td>
					</tr>
				</tbody>
			</table>
		</div>

		<footer v-if="page && page.matching > PAGE" class="flex items-center justify-end gap-2">
			<span class="text-sm text-ink-gray-6">{{ range }}</span>
			<Button
				icon="lucide-chevron-left"
				:label="__('Previous page')"
				:disabled="start === 0"
				@click="turnTo(start - PAGE)"
			/>
			<Button
				icon="lucide-chevron-right"
				data-test="next"
				:label="__('Next page')"
				:disabled="start + PAGE >= page.matching"
				@click="turnTo(start + PAGE)"
			/>
		</footer>
	</section>
</template>
