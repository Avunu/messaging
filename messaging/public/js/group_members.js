// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * Mounts the group members editor (islands/src/group_members) on the Email Group and Messaging
 * Group forms.
 *
 * Without the island (Frappe before 16.60, or a site whose assets were built without it) and on a
 * group not saved yet, the forms keep the fields frappe draws.
 */

const GROUP_MEMBERS = {
	island: "messaging.group_members",
	field: "messaging_members_html",
	section: "messaging_members_section",
};

/**
 * @typedef {import("frappe-types").Form & {
 *   group_members_island?: ReturnType<NonNullable<typeof frappe.ui.mount_island>> | null,
 * }} GroupForm
 */

/** @param {GroupForm} frm */
function mount_group_members(frm) {
	const { island, field, section } = GROUP_MEMBERS;
	const wrapper = frm.get_field(field)?.wrapper;
	if (!wrapper) return;

	const mount = (frappe.boot.ui_islands || []).includes(island) && frappe.ui.mount_island;
	const available = Boolean(mount) && !frm.is_new();
	// A Messaging Group's own members field edits the same rows.
	const own_field = frm.doctype === "Messaging Group" ? ["members"] : [];
	frm.toggle_display([field, section], available);
	frm.toggle_display(own_field, !available);
	if (!mount || !available) return;

	const is_messaging_group = frm.doctype === "Messaging Group";
	const props = {
		doctype: frm.doctype,
		name: frm.docname,
		revision: `${frm.doc.modified}:${frm.doc.total_subscribers ?? ""}`,
		readOnly: !frm.perm[0]?.write,
		// A Messaging Group's members are part of the document. An Email Group's are not.
		locked: is_messaging_group && frm.is_dirty(),
		/** @param {{ total: number }} change */
		onChanged: (change) => {
			if (is_messaging_group) {
				if (!frm.is_dirty()) frm.reload_doc();
				return;
			}
			frm.doc.total_subscribers = change.total;
			frm.refresh_field("total_subscribers");
		},
	};
	if (frm.group_members_island) {
		frm.group_members_island.update(props);
		return;
	}

	const el = document.createElement("div");
	$(wrapper).empty().append(el);
	frm.group_members_island = mount(island, el, props);
	frm.group_members_island.ready.catch((/** @type {unknown} */ error) => {
		console.error(error);
		frm.group_members_island = null;
		frm.toggle_display([field, section], false);
		frm.toggle_display(own_field, true);
	});
	// Once, however often a failed island is mounted again.
	$(frm.wrapper)
		.off("dirty.messaging")
		.on("dirty.messaging", () => mount_group_members(frm));
}

// Both doctypes load this file with their form; the first one to do so registers for both.
if (!frappe.messaging_group_members) {
	frappe.messaging_group_members = true;
	for (const doctype of ["Email Group", "Messaging Group"]) {
		frappe.ui.form.on(doctype, { refresh: mount_group_members });
	}
}
