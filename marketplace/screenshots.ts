// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

import type { Action, ShotSpec } from "./shots.d.ts";

// The demo from messaging/demo.py. Group Text Messages are named by hash, so the form is opened by
// its title.
const CHAT = "/desk/communication/view/chat";
const ROOM = ".acc-room-item";
// The banner that offers push notifications until a user answers it: "Not now" dismisses it.
const DISMISS_PUSH_BANNER: Action = { eval: "document.querySelector('.push-banner-dismiss')?.click();" };

// Open the thread whose name contains `name`.
function openRoom(name: string): Action[] {
	return [
		{ wait: 500 },
		DISMISS_PUSH_BANNER,
		{
			eval: `[...document.querySelectorAll(${JSON.stringify(ROOM)})].find((el) => el.textContent.includes(${JSON.stringify(name)}))?.querySelector(".acc-room-open")?.click();`,
		},
		{ waitFor: ".acc-chat-message" },
		{ wait: 1000 },
	];
}

function openGroupText(title: string): Action[] {
	return [
		{
			eval: `frappe.db.get_value("Group Text Message", { message_title: ${JSON.stringify(title)} }, "name").then((r) => frappe.set_route("Form", "Group Text Message", r.message.name));`,
		},
		{ waitFor: '.frappe-control[data-fieldname="message"]' },
		{ wait: 800 },
	];
}

export default {
	demo: { date: "2026-01-15", seed: 1 },
	shots: [
		{
			name: "chat",
			route: CHAT,
			alt: "The chat view: SMS and e-mail threads with unread counts on the left, and an SMS conversation with its reply box on the right",
			waitFor: ROOM,
			actions: [...openRoom("Dana"), { eval: "document.activeElement?.blur();" }],
			readme: "hero",
			featured: true,
		},
		{
			name: "contact-panel",
			route: CHAT,
			alt: "The contact panel beside an e-mail thread, with the contact's e-mail address, mobile number and linked documents",
			waitFor: ROOM,
			actions: [
				...openRoom("Ravi"),
				{ click: ".acc-room-header .acc-info-wrapper" },
				{ waitFor: ".contact-panel" },
				{ wait: 1200 },
			],
			readme: "feature",
			featured: true,
		},
		{
			name: "group-text",
			route: "/desk/group-text-message",
			alt: "A sent Group Text Message to the Volunteers group, with the comment that lists who received it",
			waitFor: ".list-row-container, .no-result",
			actions: openGroupText("Community dinner"),
			mask: [".frappe-timestamp"],
			readme: "feature",
			featured: true,
		},
		{
			name: "messaging-group",
			route: "/desk/messaging-group/Volunteers",
			alt: "The Volunteers Messaging Group with its members editor: search, status filter and each member's address and number",
			// The editor is an island, inside a shadow root of its own.
			waitForFn:
				"[...document.querySelectorAll('.frappe-control[data-fieldname=messaging_members_html] *')].some((el) => el.shadowRoot?.textContent.includes('dana.whitfield@example.com'))",
			actions: [{ wait: 800 }],
			mask: [".frappe-timestamp"],
			readme: "feature",
		},
		{
			name: "contact-spreadsheet",
			route: "/desk/query-report/Contact Spreadsheet",
			alt: "The Contact Spreadsheet: contacts in a grid with their names, addresses, numbers and SMS consent, edited in place",
			waitFor: ".dt-row .contact-check",
			// The report's running time differs each time.
			hide: [".report-footer"],
			actions: [{ wait: 800 }],
			readme: "feature",
			featured: true,
		},
	],
} satisfies ShotSpec;
