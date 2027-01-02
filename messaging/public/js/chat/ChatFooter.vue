<template>
	<div v-if="roomId" class="chat-footer-wrapper">
		<!-- Reply preview -->
		<div v-if="replyMessage" class="reply-preview">
			<div class="reply-preview-bar" />
			<div class="reply-preview-content">
				<span class="reply-preview-sender">{{ replyMessage.username || replyMessage.senderId }}</span>
				<p class="reply-preview-text">{{ truncatedReplyContent }}</p>
			</div>
			<button class="reply-preview-close" @click="$emit('clear-reply')" :title="__('Cancel reply')">
				&times;
			</button>
		</div>

		<!-- Subject, and the way to the desk's e-mail dialog -->
		<div v-if="isEmail" class="chat-footer-subject">
			<input
				v-model="subject"
				type="text"
				class="chat-subject-input"
				:placeholder="__('Subject')"
				:aria-label="__('Subject')"
				@input="subjectEdited = true"
				@keydown.enter.prevent="focusEditor"
			/>
			<button
				v-if="canPopOut"
				type="button"
				class="footer-action-btn"
				:disabled="uploading"
				:title="__('Open in the e-mail dialog')"
				:aria-label="__('Open in the e-mail dialog')"
				@click="popOut"
				v-html="popOutIcon"
			/>
		</div>

		<!-- File previews -->
		<div v-if="files.length" class="file-preview-list">
			<div v-for="(file, index) in files" :key="index" class="file-preview-item">
				<img
					v-if="file.preview && file.type?.startsWith('image/')"
					:src="file.preview"
					class="file-preview-thumb"
					alt=""
				/>
				<span v-else class="file-preview-icon">📎</span>
				<span class="file-preview-name">{{ file.name }}</span>
				<button
					class="file-preview-remove"
					:disabled="uploading"
					:title="__('Remove')"
					@click="removeFile(index)"
				>
					&times;
				</button>
			</div>
		</div>

		<!-- Editor + actions row -->
		<div class="chat-footer-input">
			<div class="editor-container" @keydown="handleKeydown">
				<Editor
					ref="editorRef"
					v-model="editorContent"
					:extensions="extensions"
					:placeholder="placeholder"
					@change="onEditorChange"
				>
					<EditorContent class="chat-editor-content" />
				</Editor>
			</div>
			<div class="chat-footer-actions">
				<button class="footer-action-btn attach-btn" @click="triggerFileUpload" :title="__('Attach file')">
					<svg
						width="20"
						height="20"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
					>
						<path
							d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"
						/>
					</svg>
				</button>
				<button
					class="footer-action-btn send-btn"
					:class="{ 'send-disabled': isEmpty || uploading }"
					:disabled="isEmpty || uploading"
					@click="sendMessage"
					:title="uploading ? __('Uploading files...') : __('Send message')"
				>
					<svg
						width="20"
						height="20"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
					>
						<line x1="22" y1="2" x2="11" y2="13" />
						<polygon points="22 2 15 22 11 13 2 9 22 2" />
					</svg>
				</button>
			</div>
			<input ref="fileInputRef" type="file" multiple style="display: none" @change="onFileSelect" />
		</div>
	</div>
</template>

<script lang="ts">
import { defineComponent, ref, computed, watch, nextTick, type PropType } from "vue";
import { Editor, EditorContent, Link, Placeholder, StarterKit } from "frappe-ui/editor";
import { plainText } from "./adapter";
import { host } from "./host";
import { icon } from "./icons";
import type { MessageFile, PopOutEvent, ReplyMessage, SendMessageEvent } from "./types";

interface FileWithPreview {
	name: string;
	type: string;
	size: number;
	file: File;
	preview?: string;
	/** Set once it is uploaded, so that sending again does not upload it again. */
	uploaded?: MessageFile;
}

/** A screen without a keyboard of its own: focusing the box would open one over the messages. */
const TOUCH = window.matchMedia("(pointer: coarse)");

export default defineComponent({
	name: "ChatFooter",
	components: {
		Editor,
		EditorContent,
	},

	props: {
		/** Sends a message. Resolves to whether that worked; if not, the box shows it again. */
		send: {
			type: Function as PropType<(event: SendMessageEvent) => Promise<boolean>>,
			required: true,
		},
		/** Goes on with this e-mail in the desk's dialog. Resolves to whether that opened. */
		openInDialog: {
			type: Function as PropType<(draft: PopOutEvent) => Promise<boolean>>,
			required: true,
		},
		/** The current room ID */
		roomId: {
			type: String,
			default: "",
		},
		/** Whether the room is an e-mail thread, whose messages have a subject */
		isEmail: {
			type: Boolean,
			default: false,
		},
		/** The subject to send with unless the user writes another */
		suggestedSubject: {
			type: String,
			default: "",
		},
		/** The message being replied to, if any */
		replyMessage: {
			type: Object as () => ReplyMessage | null,
			default: null,
		},
		/** Placeholder text for the editor */
		placeholder: {
			type: String,
			default: "",
		},
	},

	emits: {
		"clear-reply": () => true,
		typing: (_text: string) => true,
	},

	setup(props, { emit }) {
		const editorRef = ref<InstanceType<typeof Editor> | null>(null);
		const fileInputRef = ref<HTMLInputElement | null>(null);
		const editorContent = ref("");
		const currentHtml = ref("");
		const files = ref<FileWithPreview[]>([]);
		const uploading = ref(false);
		const subject = ref("");
		/** Whether the subject is the user's own, which a new message in the thread leaves alone. */
		const subjectEdited = ref(false);
		const canPopOut = Boolean(host().openEmailDialog);
		const popOutIcon = icon("maximize-2");

		// Bold, italic, lists, quotes and links: no headings (not useful in chat). frappe-ui's
		// StarterKit has no code blocks, and its editor shows no toolbar unless asked to.
		const extensions = [StarterKit.configure({ heading: false }), Placeholder, Link];

		// Check if the editor is empty (only whitespace or empty HTML tags)
		const isEmpty = computed(() => {
			const text = plainText(currentHtml.value).trim();
			return text.length === 0 && files.value.length === 0;
		});

		// Truncate reply content for preview
		const truncatedReplyContent = computed(() => {
			if (!props.replyMessage?.content) return "";
			const text = plainText(props.replyMessage.content);
			return text.length > 100 ? text.substring(0, 100) + "..." : text;
		});

		function onEditorChange(html: string | null): void {
			currentHtml.value = html ?? "";
			emit("typing", plainText(currentHtml.value).trim());
		}

		function handleKeydown(e: KeyboardEvent): void {
			// Enter without Shift sends the message. A touch keyboard has no Shift+Enter, so there it
			// starts a new line, and the button sends.
			if (TOUCH.matches) return;
			if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
				// Don't intercept if an autocomplete/suggestion popup is open
				// (TipTap slash commands, mentions, etc.)
				if (editorRef.value?.editor) {
					const popup = document.querySelector(".tippy-box, .suggestion-list, .slash-commands-list");
					if (popup) return; // Let the suggestion handle Enter
				}

				e.preventDefault();
				e.stopPropagation();
				sendMessage();
			}
		}

		async function sendMessage(): Promise<void> {
			if (isEmpty.value || uploading.value) return;

			// The conversation can change while the files upload; the message stays in this one.
			const { roomId, replyMessage } = props;

			const content = currentHtml.value;
			const ownSubject = subject.value;
			const wasEdited = subjectEdited.value;
			if (!(await uploadAll())) return;

			const sending = files.value;
			clearEditor();
			files.value = [];
			const sent = await props.send({
				roomId,
				content: plainText(content).trim() ? content : "",
				files: sending.flatMap(({ uploaded }) => uploaded ?? []),
				replyMessage: replyMessage || undefined,
				subject: props.isEmail ? ownSubject.trim() : undefined,
			});
			if (props.roomId !== roomId) return;
			if (sent) {
				// Anything written since is for the next message.
				if (subject.value === ownSubject) resetSubject();
			} else if (isEmpty.value) {
				subject.value = ownSubject;
				subjectEdited.value = wasEdited;
				editorRef.value?.editor?.commands.setContent(content);
				currentHtml.value = content;
				files.value = sending;
			}
		}

		/** Whether every file is uploaded. When not, the message stays in the box, to send again. */
		async function uploadAll(): Promise<boolean> {
			uploading.value = true;
			try {
				// One after the other: frappe would write two files of the same name into one.
				for (const file of files.value) {
					// oxlint-disable-next-line no-await-in-loop
					file.uploaded ??= await host().takeFile(file.file);
				}
				return true;
			} catch (error) {
				console.error("Failed to upload files:", error);
				host().notify((error as Error).message, "error");
				return false;
			} finally {
				uploading.value = false;
			}
		}

		/** Hands what is written over to the desk's e-mail dialog, and starts afresh here once it is open. */
		async function popOut(): Promise<void> {
			const { roomId } = props;
			if (!(await uploadAll()) || props.roomId !== roomId) return;
			const opened = await props.openInDialog({
				subject: subject.value.trim(),
				content: plainText(currentHtml.value).trim() ? currentHtml.value : "",
				files: files.value.flatMap(({ uploaded }) => uploaded ?? []),
			});
			if (!opened || props.roomId !== roomId) return;
			clearEditor();
			files.value = [];
			resetSubject();
		}

		function resetSubject(): void {
			subject.value = props.suggestedSubject;
			subjectEdited.value = false;
		}

		function focusEditor(): void {
			editorRef.value?.editor?.commands.focus();
		}

		function clearEditor(): void {
			const editor = editorRef.value?.editor;
			if (editor) {
				editor.commands.clearContent();
			}
			currentHtml.value = "";
			editorContent.value = "";
		}

		function triggerFileUpload(): void {
			fileInputRef.value?.click();
		}

		function onFileSelect(event: Event): void {
			const input = event.target as HTMLInputElement;
			if (!input.files) return;

			for (const file of Array.from(input.files)) {
				const filePreview: FileWithPreview = {
					name: file.name,
					type: file.type,
					size: file.size,
					file: file,
				};

				// Create preview for images
				if (file.type.startsWith("image/")) {
					const reader = new FileReader();
					reader.addEventListener("load", (e) => {
						filePreview.preview = e.target?.result as string;
						// Trigger reactivity
						files.value = [...files.value];
					});
					reader.readAsDataURL(file);
				}

				files.value.push(filePreview);
			}

			// Reset input
			if (input) {
				input.value = "";
			}
		}

		function removeFile(index: number): void {
			files.value.splice(index, 1);
			files.value = [...files.value];
		}

		watch(
			() => props.suggestedSubject,
			() => {
				if (!subjectEdited.value) resetSubject();
			},
			{ immediate: true },
		);
		watch(() => props.roomId, resetSubject);

		// Focus the editor when room changes
		watch(
			() => props.roomId,
			() => {
				if (TOUCH.matches) return;
				nextTick(() => {
					editorRef.value?.editor?.commands.focus();
				});
			},
		);

		// Focus editor when a reply is initiated
		watch(
			() => props.replyMessage,
			(val) => {
				if (val) {
					nextTick(() => {
						editorRef.value?.editor?.commands.focus();
					});
				}
			},
		);

		return {
			editorRef,
			fileInputRef,
			editorContent,
			currentHtml,
			files,
			isEmpty,
			uploading,
			subject,
			subjectEdited,
			canPopOut,
			popOutIcon,
			popOut,
			focusEditor,
			truncatedReplyContent,
			extensions,
			onEditorChange,
			handleKeydown,
			sendMessage,
			triggerFileUpload,
			onFileSelect,
			removeFile,
			__,
		};
	},
});
</script>

<style>
/* ============================================
   Chat Footer Styles
   ============================================ */

.chat-footer-wrapper {
	/* Private --chat-* token layer, defined once as Frappe equivalents so it
	   follows the active theme automatically . */
	--chat-footer-bg: var(--card-bg);
	--chat-input-bg: var(--control-bg);
	--chat-file-bg: var(--subtle-fg);
	--chat-reply-bg: var(--surface-gray-2);
	--chat-text-color: var(--text-color);
	--chat-text-muted: var(--text-muted);
	--chat-border-color: var(--border-color);
	--chat-icon-color: var(--text-muted);
	--chat-icon-hover-color: var(--text-color);
	--chat-btn-hover-bg: var(--fg-hover-color);

	border-top: 1px solid var(--chat-border-color);
	background: var(--chat-footer-bg);
	padding: 8px 12px;
}

/* Reply preview */
.reply-preview {
	display: flex;
	align-items: flex-start;
	gap: 8px;
	padding: 8px;
	margin-bottom: 8px;
	background: var(--chat-reply-bg);
	border-radius: var(--border-radius);
}

.reply-preview-bar {
	width: 3px;
	min-height: 100%;
	align-self: stretch;
	background: var(--chat-text-color);
	border-radius: 2px;
	flex-shrink: 0;
}

.reply-preview-content {
	flex: 1;
	min-width: 0;
	overflow: hidden;
}

.reply-preview-sender {
	font-size: var(--text-xs);
	font-weight: var(--weight-semibold);
	color: var(--chat-text-color);
	display: block;
	margin-bottom: 2px;
}

.reply-preview-text {
	margin: 0;
	font-size: var(--text-sm);
	color: var(--chat-text-muted);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}

.reply-preview-close {
	background: none;
	border: none;
	font-size: var(--text-xl);
	cursor: pointer;
	color: var(--chat-text-muted);
	padding: 0 4px;
	line-height: 1;
	flex-shrink: 0;
}

.reply-preview-close:hover {
	color: var(--red-500);
}

/* Subject */
.chat-footer-subject {
	display: flex;
	align-items: center;
	gap: 8px;
	margin-bottom: 8px;
}

.chat-subject-input {
	flex: 1;
	min-width: 0;
	height: 32px;
	padding: 0 12px;
	border: 1px solid var(--chat-border-color);
	border-radius: var(--border-radius);
	background: var(--chat-input-bg);
	color: var(--chat-text-color);
	font-size: var(--text-md);
}

/* File previews */
.file-preview-list {
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
	margin-bottom: 8px;
}

.file-preview-item {
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 4px 8px;
	background: var(--chat-file-bg);
	border-radius: var(--border-radius);
	font-size: var(--text-sm);
}

.file-preview-thumb {
	width: 28px;
	height: 28px;
	object-fit: cover;
	border-radius: var(--border-radius-tiny);
}

.file-preview-icon {
	font-size: var(--text-lg);
}

.file-preview-name {
	max-width: 120px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	color: var(--chat-text-color);
}

.file-preview-remove {
	background: none;
	border: none;
	font-size: var(--text-lg);
	cursor: pointer;
	color: var(--chat-text-muted);
	padding: 0 2px;
	line-height: 1;
}

.file-preview-remove:hover {
	color: var(--red-500);
}

/* Editor + actions row */
.chat-footer-input {
	display: flex;
	align-items: flex-end;
	gap: 8px;
}

.editor-container {
	flex: 1;
	min-width: 0;
	border: 1px solid var(--chat-border-color);
	border-radius: var(--border-radius);
	overflow: hidden;
	background: var(--chat-input-bg);
}

/* Editor overrides for chat context */
.editor-container .chat-editor-content {
	border: none !important;
	outline: none !important;
	max-height: 150px;
	min-height: 36px;
	overflow-y: auto;
	padding: 8px 12px;
	font-size: var(--text-md);
	line-height: 1.4;
}

.editor-container .chat-editor-content .ProseMirror {
	min-height: 20px;
	max-width: none !important;
	padding: 0;
	outline: none;
}

.editor-container .chat-editor-content .ProseMirror p {
	margin: 0;
}

.editor-container .chat-editor-content .ProseMirror p.is-editor-empty:first-child::before {
	color: var(--text-light);
	content: attr(data-placeholder);
	float: left;
	height: 0;
	pointer-events: none;
}

/* Chat footer action buttons */
.chat-footer-actions {
	display: flex;
	align-items: center;
	gap: 4px;
	padding-bottom: 4px;
}

.footer-action-btn {
	background: none;
	border: none;
	cursor: pointer;
	padding: 6px;
	border-radius: var(--border-radius);
	color: var(--chat-icon-color);
	transition: all 0.15s ease;
	display: flex;
	align-items: center;
	justify-content: center;
}

.footer-action-btn:hover {
	background: var(--chat-btn-hover-bg);
	color: var(--chat-icon-hover-color);
}

.send-btn:not(.send-disabled) {
	color: var(--primary);
}

.send-btn.send-disabled {
	opacity: 0.4;
	cursor: not-allowed;
}

/* Responsive */
@media (max-width: 768px) {
	.chat-footer-wrapper {
		padding: 6px 8px;
	}

	.editor-container .chat-editor-content {
		max-height: 100px;
		font-size: 16px; /* Prevent zoom on iOS */
	}
}
</style>
