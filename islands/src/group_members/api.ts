// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The endpoints of messaging/messaging/api/group_members.py. */

export type GroupDoctype = "Email Group" | "Messaging Group";
export type MemberStatus = "All" | "Subscribed" | "Unsubscribed";

export interface Group {
	doctype: GroupDoctype;
	name: string;
}

export interface Member {
	id: string;
	title: string;
	email: string | null;
	phone: string | null;
	contact: string | null;
	unsubscribed: boolean;
}

export interface MembersPage {
	members: Member[];
	matching: number;
	total: number;
	unsubscribed: number;
	linked_group: string | null;
}

export interface Change {
	changed: number;
	skipped: number;
	unknown: string[];
	total: number;
}

export interface MembersQuery {
	search: string;
	status: MemberStatus;
	start: number;
	page_length: number;
}

const BASE = "messaging.messaging.api.group_members";

/** The desk shows a server error itself, so a caller only has to stop. */
async function call<T>(method: string, args: Record<string, unknown>, type: "GET" | "POST"): Promise<T> {
	const response = await frappe.call<T>({ method: `${BASE}.${method}`, args, type });
	return response.message as T;
}

export const api = {
	members: (group: Group, query: MembersQuery) =>
		call<MembersPage>("get_members", { ...group, ...query }, "GET"),
	contacts: (group: Group, txt: string) => call<Member[]>("search_contacts", { ...group, txt }, "GET"),
	add: (group: Group, what: { contacts?: string[]; emails?: string }) =>
		call<Change>("add_members", { ...group, ...what }, "POST"),
	remove: (group: Group, ids: string[]) => call<Change>("remove_members", { ...group, ids }, "POST"),
	setUnsubscribed: (group: Group, ids: string[], unsubscribed: boolean) =>
		call<Change>("set_unsubscribed", { name: group.name, ids, unsubscribed }, "POST"),
};

export type GroupApi = typeof api;
