// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

import type { MessageFile } from "./types";

/** What frappe's upload_file answers about the File it made. */
export interface UploadedFile {
	name: string;
	file_name: string;
	file_url: string;
	file_size: number;
}

/** Of a frappe answer, a JSON list of the messages it would show, each itself JSON. */
export function serverMessage(response: { _server_messages?: string }): string {
	try {
		const [first] = JSON.parse(response._server_messages ?? "[]") as string[];
		return first ? (JSON.parse(first) as { message?: string }).message || "" : "";
	} catch {
		return "";
	}
}

/** What upload_file takes, for a private File that the message it is sent with then takes over. */
export function uploadForm(file: Blob, name: string): FormData {
	const body = new FormData();
	body.append("file", file, name);
	body.append("is_private", "1");
	body.append("folder", "Home/Attachments");
	return body;
}

export const fileExtension = (name: string): string => name.split(".").pop() ?? "";

export const toMessageFile = (uploaded: UploadedFile, file: Blob, name: string): MessageFile => ({
	name: uploaded.file_name,
	type: file.type,
	extension: fileExtension(name),
	url: uploaded.file_url,
	size: file.size,
	docname: uploaded.name,
});

/** Uploads a file now. */
export async function uploadFile(file: File, csrfToken: string): Promise<MessageFile> {
	const response = await fetch("/api/method/upload_file", {
		method: "POST",
		headers: { Accept: "application/json", "X-Frappe-CSRF-Token": csrfToken },
		body: uploadForm(file, file.name),
	});
	const result = (await response.json().catch(() => ({}))) as {
		message?: UploadedFile;
		_server_messages?: string;
	};
	if (!response.ok || !result.message) {
		throw new Error(serverMessage(result) || __("{0} could not be uploaded", [file.name]));
	}
	return toMessageFile(result.message, file, file.name);
}
