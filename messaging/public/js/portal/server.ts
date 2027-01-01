// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** Calls to the server, for the page and for the service worker, which has no `window`. */

import { serverMessage } from "../chat/upload.ts";

/** No answer: the device is offline, or the server is down for a moment. Trying again can help. */
export class UnreachableError extends Error {}

/** The server refused. */
export class ServerError extends Error {
	constructor(
		message: string,
		readonly status: number,
		readonly type: string,
	) {
		super(message);
	}
}

export interface Session {
	user: string;
	csrf_token: string;
}

/** What a proxy answers with while the server behind it is down, and a server with too much to do. */
const TRY_AGAIN = new Set([429, 502, 503, 504]);
const TIMEOUT = 60_000;
/** Attachments take their time on a phone's connection. */
const UPLOAD_TIMEOUT = 300_000;

interface Answer {
	message?: unknown;
	exc_type?: string;
	_server_messages?: string;
}

async function request(method: string, init: RequestInit, timeout: number): Promise<unknown> {
	let response: Response;
	let answer: Answer | null;
	try {
		response = await fetch(`/api/method/${method}`, { ...init, signal: AbortSignal.timeout(timeout) });
		const text = await response.text();
		answer = JSON.parse(text.startsWith("{") ? text : "null") as Answer | null;
	} catch (error) {
		throw new UnreachableError(`${method}: ${(error as Error).message}`, { cause: error });
	}
	// An answer that is not frappe's comes from something in between, such as a hotel's sign-in page.
	if (TRY_AGAIN.has(response.status) || (!answer && response.ok)) {
		throw new UnreachableError(`${method}: ${response.status}`);
	}
	if (!response.ok) {
		throw new ServerError(serverMessage(answer ?? {}), response.status, answer?.exc_type ?? "");
	}
	return answer?.message;
}

/** Calls a server method with JSON, or uploads a form. */
export async function post<T>(
	method: string,
	body: Record<string, unknown> | FormData,
	csrfToken: string,
): Promise<T> {
	const isForm = body instanceof FormData;
	const headers: Record<string, string> = {
		Accept: "application/json",
		"X-Frappe-CSRF-Token": csrfToken,
	};
	if (!isForm) headers["Content-Type"] = "application/json";
	return (await request(
		method,
		{ method: "POST", headers, body: isForm ? body : JSON.stringify(body) },
		isForm ? UPLOAD_TIMEOUT : TIMEOUT,
	)) as T;
}

/** Who is signed in now, or null when nobody is. */
export async function getSession(): Promise<Session | null> {
	try {
		const init = { headers: { Accept: "application/json" }, cache: "no-store" } as const;
		return (await request("messaging.portal.get_session", init, TIMEOUT)) as Session;
	} catch (error) {
		if (error instanceof ServerError && [401, 403].includes(error.status)) return null;
		throw error;
	}
}
