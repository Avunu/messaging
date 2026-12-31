// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** How the chat component looks and reads inside the desk. */

import type { Strings, Styles } from "@advanced-chat/components";

/**
 * The component's colours as the desk's own variables, which change with the desk's theme. The
 * ones left out keep the component's light or dark palette.
 */
export const deskStyles: Partial<Styles> = {
	"--chat-color": "var(--text-color)",
	"--chat-color-button": "var(--neutral)",
	"--chat-color-button-clear": "var(--text-color)",
	"--chat-bg-color-button": "var(--primary)",
	"--chat-bg-color-input": "var(--control-bg)",
	"--chat-color-spinner": "var(--text-muted)",
	"--chat-color-placeholder": "var(--text-light)",
	"--chat-color-caret": "var(--text-color)",
	"--chat-border-style": "1px solid var(--border-color)",
	"--chat-border-style-input": "1px solid var(--border-color)",
	"--chat-border-color-input-selected": "var(--border-color)",
	"--chat-bg-scroll-icon": "var(--fg-color)",
	"--chat-container-border": "0",
	"--chat-container-border-radius": "0",
	"--chat-container-box-shadow": "none",
	"--chat-header-bg-color": "var(--card-bg)",
	"--chat-header-color-name": "var(--text-color)",
	"--chat-header-color-info": "var(--text-muted)",
	"--chat-content-bg-color": "var(--fg-color)",
	"--chat-sidemenu-bg-color": "var(--card-bg)",
	"--chat-sidemenu-bg-color-hover": "var(--fg-hover-color)",
	"--chat-sidemenu-bg-color-active": "var(--surface-gray-2)",
	"--chat-sidemenu-color-active": "var(--text-color)",
	"--chat-sidemenu-border-color-search": "var(--border-color)",
	"--chat-dropdown-bg-color": "var(--fg-color)",
	"--chat-dropdown-bg-color-hover": "var(--fg-hover-color)",
	"--chat-message-bg-color": "var(--surface-gray-2)",
	"--chat-message-bg-color-me": "var(--surface-blue-2, var(--blue-100))",
	"--chat-message-color": "var(--text-color)",
	"--chat-message-color-started": "var(--text-light)",
	"--chat-message-color-username": "var(--text-muted)",
	"--chat-message-color-timestamp": "var(--text-muted)",
	"--chat-message-bg-color-date": "var(--surface-gray-2)",
	"--chat-message-color-date": "var(--text-muted)",
	"--chat-message-bg-color-reply": "var(--subtle-fg)",
	"--chat-message-color-reply-username": "var(--text-color)",
	"--chat-message-color-reply-content": "var(--text-muted)",
	"--chat-message-color-tag": "var(--text-color)",
	"--chat-room-color-username": "var(--text-color)",
	"--chat-room-color-message": "var(--text-muted)",
	"--chat-room-color-timestamp": "var(--text-light)",
	"--chat-room-color-online": "var(--green-500)",
	"--chat-room-color-offline": "var(--gray-500)",
	"--chat-room-bg-color-badge": "var(--primary)",
	"--chat-room-color-badge": "var(--neutral)",
	"--chat-icon-color-search": "var(--text-muted)",
	"--chat-icon-color-toggle": "var(--text-color)",
	"--chat-icon-color-menu": "var(--text-color)",
	"--chat-icon-color-close": "var(--text-muted)",
	"--chat-icon-color-file": "var(--text-muted)",
	"--chat-icon-color-document": "var(--text-muted)",
	"--chat-icon-color-checkmark": "var(--text-muted)",
	"--chat-icon-color-checkmark-seen": "var(--text-muted)",
	"--chat-icon-color-dropdown-message": "var(--text-muted)",
	"--chat-icon-bg-dropdown-message": "transparent",
	"--chat-icon-color-dropdown-room": "var(--text-muted)",
	"--chat-icon-color-dropdown-scroll": "var(--text-color)",
};

/** The component's texts, in the user's language. */
export const chatStrings = (): Partial<Strings> => ({
	"chats.empty": __("No conversations"),
	"chats.search.placeholder": __("Search"),
	"chat.empty": __("Select a conversation"),
	"chat.messages.empty": __("No messages"),
	"chat.messages.new": __("New Messages"),
	"chat.message.deleted": __("This message was deleted"),
	// Tapping it opens the message's details (ChatWindow.vue).
	"chat.message.failure": __("Failed to send. Tap for details."),
	"chat.typing": __("is typing..."),
	"chat.cancel-selection": __("Cancel"),
	"chat.scroll-to-bottom": __("Scroll to the latest message"),
	"chat.user.is-online": __("is online"),
	// The line under a conversation's name says how the person is reached (adapter.ts).
	"chat.user.last-seen": "",
});
