// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/**
 * The editable grid over contact_spreadsheet.py: double-click a cell, or press Enter on it, to
 * change it; click a checkbox to change that. Every change is saved at once, and the row then shows
 * what the server stored, which may differ from what was typed (a number becomes E.164).
 *
 * @typedef {Record<string, string | number | null | undefined> & { name: string }} ContactRow
 * @typedef {{ rows: ContactRow[], errors: Record<string, string> }} BulkUpdateResult
 */

(function () {
	const MODULE = "messaging.messaging.report.contact_spreadsheet.contact_spreadsheet";
	const CHECK_FIELDS = new Set(["consent_sms", "unsubscribed"]);
	const PRIMARY_FIELDS = new Set(["email_id", "mobile_no", "phone"]);
	/** What can be set for several contacts at once: BULK_FIELDS in contact_spreadsheet.py. */
	const BULK_FIELDS = () => [
		{ value: "consent_sms", label: __("SMS Consent"), fieldtype: "Check" },
		{ value: "unsubscribed", label: __("Unsubscribed"), fieldtype: "Check" },
		{ value: "company_name", label: __("Company"), fieldtype: "Data" },
		{ value: "designation", label: __("Designation"), fieldtype: "Data" },
		{ value: "salutation", label: __("Salutation"), fieldtype: "Link", options: "Salutation" },
		{ value: "gender", label: __("Gender"), fieldtype: "Link", options: "Gender" },
	];

	const can_edit = () => frappe.model.can_write("Contact");

	/** The grid's own rows, in the order its row indices count. */
	const grid_rows = () =>
		/** @type {ContactRow[]} */ (frappe.query_report?.datatable?.datamanager.data ?? []);

	/** Show rows as the server stored them, without loading the report again. */
	function show_rows(/** @type {ContactRow[]} */ rows) {
		const datatable = frappe.query_report?.datatable;
		if (!datatable) return;
		const by_name = new Map(rows.map((row) => [row.name, row]));
		grid_rows().forEach((shown, index) => {
			const stored = by_name.get(shown.name);
			if (!stored) return;
			Object.assign(shown, stored);
			for (const column of datatable.datamanager.getColumns()) {
				const field = String(column.id);
				if (column.colIndex !== undefined && field in stored) {
					datatable.cellmanager.updateCell(column.colIndex, index, stored[field] ?? "", true);
				}
			}
		});
	}

	/** The save under way, so changes are stored, and their answers shown, in the order they were made. */
	let last_save = Promise.resolve();

	/** Save a cell. When that fails, frappe.call has shown why, and the row shows its old values. */
	function save_cell(
		/** @type {ContactRow} */ row,
		/** @type {string} */ field,
		/** @type {unknown} */ value,
	) {
		last_save = last_save.then(async () => {
			try {
				const response = await frappe.call({
					method: `${MODULE}.update_contact`,
					args: { contact: row.name, fieldname: field, value },
				});
				const stored = /** @type {ContactRow} */ (response.message);
				show_rows([stored]);
				if (value && PRIMARY_FIELDS.has(field) && field in stored && !stored[field]) {
					frappe.show_alert({
						message: __("{0} was saved on the contact, but it cannot be the primary mobile number", [
							frappe.utils.escape_html(String(value)),
						]),
						indicator: "orange",
					});
				}
			} catch {
				show_rows([row]);
			}
		});
		return last_save;
	}

	/** @type {import("frappe-types").DataTableGetEditor} */
	function get_editor(_col, _row, _value, parent, column, _cells, data) {
		const field = String(column?.id ?? "");
		if (!data || !column || !can_edit()) return false;
		const row = /** @type {ContactRow} */ (data);

		const control = /** @type {import("frappe-types").ControlData | undefined} */ (
			frappe.ui.form.make_control({
				df:
					column["fieldtype"] === "Link"
						? { fieldtype: "Link", fieldname: field, options: String(column["options"]) }
						: { fieldtype: "Data", fieldname: field },
				parent,
				render_input: true,
				only_input: true,
			})
		);
		if (!control) return false;
		// A second double-click would have the grid build the editor again and drop what was typed.
		parent.addEventListener("dblclick", (event) => event.stopPropagation());

		return {
			initValue(value) {
				control.set_value(value ?? "");
				setTimeout(() => control.$input?.trigger("focus").trigger("select"), 50);
			},
			getValue: () => String(control.$input?.val() ?? "").trim(),
			setValue(value) {
				if (value !== (row[field] ?? "")) save_cell(row, field, value);
			},
		};
	}

	function checked_contacts() {
		const rows = grid_rows();
		const checked = frappe.query_report?.datatable?.rowmanager.getCheckedRows() ?? [];
		return checked.flatMap((index) => rows[Number(index)]?.name ?? []);
	}

	/** The checked contacts; without any, says so and returns none. */
	function selection() {
		const contacts = checked_contacts();
		if (!contacts.length) frappe.show_alert({ message: __("Select contacts first"), indicator: "orange" });
		return contacts;
	}

	function edit_selected() {
		const contacts = selection();
		if (!contacts.length) return;
		const fields = BULK_FIELDS();
		const dialog = new frappe.ui.Dialog({
			title: __("Edit {0} contacts", [contacts.length]),
			fields: [
				{
					fieldname: "field",
					fieldtype: "Select",
					label: __("Field"),
					options: fields.map(({ value, label }) => ({ value, label })),
					default: "consent_sms",
					reqd: 1,
				},
				...fields.map(({ value, label, fieldtype, options }) => ({
					fieldname: value,
					fieldtype,
					label,
					options: options ?? "",
					depends_on: `eval:doc.field === "${value}"`,
				})),
			],
			primary_action_label: __("Update"),
			async primary_action(/** @type {Record<string, string>} */ values) {
				const field = values["field"] ?? "";
				const response = await frappe.call({
					method: `${MODULE}.update_contacts`,
					args: { contacts, fieldname: field, value: values[field] ?? "" },
					freeze: true,
				});
				dialog.hide();
				report_bulk(/** @type {BulkUpdateResult} */ (response.message));
			},
		});
		dialog.show();
	}

	function report_bulk(/** @type {BulkUpdateResult} */ { rows, errors }) {
		show_rows(rows);
		const failed = Object.entries(errors);
		if (!failed.length) {
			frappe.show_alert({ message: __("{0} contacts updated", [rows.length]), indicator: "green" });
			return;
		}
		const escape = frappe.utils.escape_html;
		frappe.msgprint({
			title: __("{0} updated, {1} not", [rows.length, failed.length]),
			indicator: "orange",
			message: failed.map(([name, error]) => `<b>${escape(name)}</b>: ${escape(error)}`).join("<br>"),
		});
	}

	function add_selected_to_group() {
		const contacts = selection();
		if (!contacts.length) return;
		frappe.prompt(
			{
				fieldname: "group_name",
				label: __("Messaging Group"),
				fieldtype: "Link",
				options: "Messaging Group",
				reqd: 1,
			},
			async ({ group_name }) => {
				await frappe.call({
					method: "messaging.messaging.custom.contact.bulk_add_to_group",
					args: { doc_names: JSON.stringify(contacts), group_name },
					freeze: true,
				});
				frappe.show_alert({ message: __("Added to {0}", [group_name]), indicator: "green" });
				frappe.query_report?.refresh();
			},
			__("Add {0} contacts to a group", [contacts.length]),
		);
	}

	const reports = (frappe.query_reports ??= {});
	reports["Contact Spreadsheet"] = {
		filters: [
			{ fieldname: "search", label: __("Name, email or number"), fieldtype: "Data" },
			{ fieldname: "company_name", label: __("Company"), fieldtype: "Data" },
			...(frappe.model.can_read("Messaging Group")
				? [
						{
							fieldname: "messaging_group",
							label: __("Messaging Group"),
							fieldtype: "Link",
							options: "Messaging Group",
						},
					]
				: []),
			{
				fieldname: "missing",
				label: __("Missing"),
				fieldtype: "Select",
				options: [
					{ value: "", label: __("Missing…") },
					{ value: "Email", label: __("No email") },
					{ value: "Mobile", label: __("No mobile") },
					{ value: "SMS Consent", label: __("No SMS consent") },
				],
			},
			{
				fieldname: "subscription",
				label: __("Subscription"),
				fieldtype: "Select",
				options: [
					{ value: "", label: __("Any subscription") },
					{ value: "Subscribed", label: __("Subscribed") },
					{ value: "Unsubscribed", label: __("Unsubscribed") },
				],
			},
		],

		formatter(value, row, column, data, default_formatter) {
			const field = String(column.fieldname ?? "");
			if (!data || !CHECK_FIELDS.has(field)) return default_formatter(value, row, column, data);
			return (
				`<input type="checkbox" class="contact-check" data-field="${field}"` +
				` data-contact="${frappe.utils.escape_html(String(data["name"]))}"` +
				` aria-label="${frappe.utils.escape_html(String(column.label ?? field))}"` +
				`${Number(value) ? " checked" : ""}${can_edit() ? "" : " disabled"}>`
			);
		},

		get_datatable_options: (options) => ({
			...options,
			columns: options.columns ?? [],
			checkboxColumn: true,
			getEditor: get_editor,
		}),

		onload(report) {
			report.page.add_inner_button(__("New Contact"), () => frappe.new_doc("Contact"));
			if (can_edit()) report.page.add_inner_button(__("Edit Selected"), edit_selected);
			if (frappe.model.can_write("Messaging Group")) {
				report.page.add_inner_button(__("Add to Group"), add_selected_to_group);
			}

			report.$report.on("change", ".contact-check", (/** @type {JQuery.TriggeredEvent} */ event) => {
				const input = /** @type {HTMLInputElement} */ (event.currentTarget);
				const row = grid_rows().find(({ name }) => name === input.dataset["contact"]);
				if (row) save_cell(row, String(input.dataset["field"]), Number(input.checked));
			});
		},
	};
})();
