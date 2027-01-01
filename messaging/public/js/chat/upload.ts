// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

import type { MessageFile } from "./types";

/** What frappe's upload_file answers: the File, or on an error the messages it would show. */
interface UploadResponse {
	message?: { name: string; file_name: string; file_url: string; file_size: number };
	/** A JSON list of messages, each itself JSON. */
	_server_messages?: string;
}

function serverMessage(response: UploadResponse): string {
	try {
		const [first] = JSON.parse(response._server_messages ?? "[]") as string[];
		return first ? (JSON.parse(first) as { message?: string }).message || "" : "";
	} catch {
		return "";
	}
}

/** Uploads a file as a private File, which the message it is sent with then takes over. */
export async function uploadFile(file: File): Promise<MessageFile> {
	const body = new FormData();
	body.append("file", file, file.name);
	body.append("is_private", "1");
	body.append("folder", "Home/Attachments");

	const response = await fetch("/api/method/upload_file", {
		method: "POST",
		headers: { Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token },
		body,
	});
	const result = (await response.json().catch(() => ({}))) as UploadResponse;
	if (!response.ok || !result.message) {
		throw new Error(
			serverMessage(result) || __("{0} could not be uploaded", [frappe.utils.escape_html(file.name)]),
		);
	}
	return {
		name: result.message.file_name,
		type: file.type,
		extension: file.name.split(".").pop() ?? "",
		url: result.message.file_url,
		size: file.size,
		docname: result.message.name,
	};
}
