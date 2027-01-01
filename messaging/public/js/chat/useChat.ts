// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The chat's state, and what loads and changes it. */

import { computed, onBeforeUnmount, ref, watch, type ComputedRef, type Ref } from "vue";
import {
	actOnRoom,
	deleteMessage,
	getCurrentUser,
	getMessages,
	getRoom,
	getRooms,
	getUnreadCounts,
	markMessagesSeen,
	recallCurrentUser,
	recallMessages,
	recallRooms,
	sendMessage,
	type RoomEndpoint,
} from "./api";
import { host } from "./host";
import type {
	ActionResponse,
	CommunicationMedium,
	CurrentUser,
	Message,
	MessagesResponse,
	NewCommunication,
	Room,
	RoomFolder,
	SendMessageEvent,
} from "./types";

const ROOMS_PER_PAGE = 20;
const MESSAGES_PER_PAGE = 50;
const SEARCH_DELAY = 300;

export interface UseChatReturn {
	currentUser: Ref<CurrentUser | null>;
	rooms: Ref<Room[]>;
	currentRoom: ComputedRef<Room | null>;
	/** The open conversation's messages, then the ones that are still to be sent. */
	messages: ComputedRef<Message[]>;
	/** Whether the open conversation is on screen; the view keeps it up to date. */
	conversationShown: Ref<boolean>;
	loadingRooms: Ref<boolean>;
	loadingMessages: Ref<boolean>;
	roomsLoaded: Ref<boolean>;
	messagesLoaded: Ref<boolean>;
	search: Ref<string>;
	medium: Ref<CommunicationMedium | "All">;
	folder: Ref<RoomFolder>;
	/** Only conversations with unread messages. */
	unreadOnly: Ref<boolean>;
	unreadCounts: Ref<Partial<Record<CommunicationMedium, number>>>;

	initialize: () => Promise<void>;
	fetchMoreRooms: () => Promise<void>;
	openRoom: (roomId: string) => Promise<void>;
	/** Bring one conversation up to date, as after its contact was created. */
	refreshRoom: (roomId: string) => Promise<void>;
	fetchOlderMessages: () => Promise<void>;
	send: (event: SendMessageEvent) => Promise<boolean>;
	markRead: (roomId: string, options?: { quiet?: boolean }) => Promise<void>;
	markUnread: (roomId: string) => Promise<ActionResponse>;
	/** Runs an action that takes the room out of the folder on screen. */
	moveRoom: (endpoint: RoomEndpoint, roomId: string) => Promise<ActionResponse>;
	removeMessage: (name: string) => Promise<ActionResponse>;
}

/** The room a new Communication belongs to, as room_identifier (api/chat/helpers.py) decides it. */
export function roomIdOf(comm: NewCommunication): string {
	const medium = comm.communication_medium || "Email";
	if (medium === "SMS" || medium === "Phone") return `${medium}:${comm.phone_no ?? ""}`;
	if (comm.sent_or_received === "Received") return `${medium}:${comm.sender ?? ""}`;
	return `${medium}:${comm.recipients?.split(",")[0]?.trim() ?? ""}`;
}

/** The rooms of `first` in its order, then the ones of `rest` it does not name. */
export function mergeRooms(first: Room[], rest: Room[]): Room[] {
	const seen = new Set(first.map((room) => room.roomId));
	return [...first, ...rest.filter((room) => !seen.has(room.roomId))];
}

export function useChat(): UseChatReturn {
	const currentUser = ref<CurrentUser | null>(null);
	const rooms = ref<Room[]>([]);
	/** Kept apart from `rooms`, so a search that leaves the open conversation out does not close it. */
	const openedRoom = ref<Room | null>(null);
	const messages = ref<Message[]>([]);
	const queued = ref<Message[]>([]);
	/** Whether the open conversation is on screen: on a narrow one the list may be instead. */
	const conversationShown = ref(true);
	const loadingRooms = ref(false);
	const loadingMessages = ref(false);
	const roomsLoaded = ref(false);
	const messagesLoaded = ref(false);
	const search = ref("");
	const medium = ref<CommunicationMedium | "All">("All");
	const folder = ref<RoomFolder>("Inbox");
	const unreadOnly = ref(false);
	const unreadCounts = ref<Partial<Record<CommunicationMedium, number>>>({});

	let roomsPage = 0;
	let messagesPage = 0;
	let fetchingRooms = false;
	// What was asked for last: a slower answer to an earlier question is dropped.
	let roomsRequest = 0;
	let messagesRequest = 0;

	const shownMessages = computed(() => [...messages.value, ...queued.value]);

	const currentRoom = computed(() => {
		const opened = openedRoom.value;
		return rooms.value.find((room) => room.roomId === opened?.roomId) ?? opened;
	});

	const roomsQuery = (page: number) => ({
		page,
		limit: ROOMS_PER_PAGE,
		search: search.value,
		medium: medium.value,
		folder: folder.value,
		unread: unreadOnly.value,
	});
	const queryRooms = (page: number) => getRooms(roomsQuery(page));

	/** Load the first page over again. The list stays on screen meanwhile, unless it is empty. */
	async function reloadRooms(): Promise<void> {
		const request = ++roomsRequest;
		loadingRooms.value = rooms.value.length === 0;
		if (loadingRooms.value) {
			const kept = await recallRooms(roomsQuery(1));
			if (request !== roomsRequest) return;
			if (kept) {
				rooms.value = kept.rooms;
				loadingRooms.value = false;
			}
		}
		try {
			const response = await queryRooms(1);
			if (request !== roomsRequest) return;
			rooms.value = response.rooms;
			roomsLoaded.value = !response.hasMore;
			roomsPage = 1;
		} catch (error) {
			// The host has shown why; stop the list from asking again.
			roomsLoaded.value = true;
			console.error("Failed to fetch rooms:", error);
		} finally {
			if (request === roomsRequest) loadingRooms.value = false;
		}
	}

	async function fetchMoreRooms(): Promise<void> {
		if (fetchingRooms || loadingRooms.value || roomsLoaded.value || !roomsPage) return;
		const request = roomsRequest;
		fetchingRooms = true;
		try {
			const response = await queryRooms(roomsPage + 1);
			if (request !== roomsRequest) return;
			rooms.value = mergeRooms(rooms.value, response.rooms);
			roomsLoaded.value = !response.hasMore;
			roomsPage++;
		} catch (error) {
			roomsLoaded.value = true;
			console.error("Failed to fetch more rooms:", error);
		} finally {
			fetchingRooms = false;
		}
	}

	async function loadMessages(roomId: string, page: number): Promise<void> {
		const request = ++messagesRequest;
		loadingMessages.value = true;
		const query = { room_id: roomId, page, limit: MESSAGES_PER_PAGE };
		if (page === 1 && !messages.value.length) {
			const kept = await recallMessages(query);
			if (request !== messagesRequest) return;
			if (kept) messages.value = kept.messages;
		}
		try {
			const response = await getMessages(query);
			if (request !== messagesRequest) return;
			showPage(response, page);
		} catch (error) {
			console.error("Failed to fetch messages:", error);
		} finally {
			if (request === messagesRequest) loadingMessages.value = false;
		}
	}

	/** The newest page takes its part of what is shown; the older pages above it stay. */
	function showPage({ messages: loaded, hasMore }: MessagesResponse, page: number): void {
		const fresh = new Set(loaded.map(({ _id }) => _id));
		const others = messages.value.filter(({ _id }) => !fresh.has(_id));
		if (page === 1) {
			const overlap = messages.value.findIndex(({ _id }) => fresh.has(_id));
			messages.value = [...(overlap > 0 ? messages.value.slice(0, overlap) : []), ...loaded];
		} else {
			messages.value = [...loaded, ...others];
		}
		if (page >= messagesPage) messagesLoaded.value = !hasMore;
		messagesPage = Math.max(messagesPage, page);
	}

	/**
	 * A room the list does not show: on a later page, in another folder, left out by a filter, or
	 * with no messages yet.
	 */
	async function lookUpRoom(roomId: string): Promise<Room | undefined> {
		try {
			return await getRoom(roomId);
		} catch {
			// api.ts has logged it, and the host has shown why.
			return undefined;
		}
	}

	async function openRoom(asked: string): Promise<void> {
		const room = rooms.value.find((one) => one.roomId === asked) ?? (await lookUpRoom(asked));
		if (!room) return;
		// A typed number comes back in the form its conversation is kept under.
		const { roomId } = room;
		if (openedRoom.value?.roomId !== roomId) {
			messages.value = [];
			queued.value = [];
		}
		openedRoom.value = room;
		messagesLoaded.value = false;
		messagesPage = 0;
		await Promise.all([loadMessages(roomId, 1), refreshQueue()]);
		if (room.unreadCount) await readIfShown();
	}

	/** Mark the open conversation read, if it is on screen: not behind the list, nor in another tab. */
	async function readIfShown(): Promise<void> {
		const room = currentRoom.value;
		if (!room || !conversationShown.value || document.visibilityState === "hidden") return;
		try {
			await markRead(room.roomId, { quiet: true });
		} catch {
			// api.ts has logged it. Opening the conversation again tries again.
		}
	}

	/** The messages of the open conversation that are still to be sent. */
	async function refreshQueue(): Promise<void> {
		const roomId = openedRoom.value?.roomId;
		const waiting = (roomId && (await host().outbox?.waiting(roomId))) || [];
		if (openedRoom.value?.roomId === roomId) queued.value = waiting;
	}

	async function refreshRoom(roomId: string): Promise<void> {
		const room = await lookUpRoom(roomId);
		if (!room) return;
		patchRoom(roomId, room);
		if (openedRoom.value?.roomId === roomId) openedRoom.value = room;
	}

	async function fetchOlderMessages(): Promise<void> {
		if (!openedRoom.value || loadingMessages.value || messagesLoaded.value) return;
		await loadMessages(openedRoom.value.roomId, messagesPage + 1);
	}

	const patchRoom = (roomId: string, patch: Partial<Room>): void => {
		rooms.value = rooms.value.map((room) => (room.roomId === roomId ? { ...room, ...patch } : room));
	};

	async function refreshUnreadCount(): Promise<void> {
		try {
			unreadCounts.value = await getUnreadCounts();
			host().unreadChanged?.(unreadCounts.value);
		} catch (error) {
			console.error("Failed to get unread count:", error);
		}
	}

	async function markRead(roomId: string, options?: { quiet?: boolean }): Promise<void> {
		await markMessagesSeen(roomId, options);
		patchRoom(roomId, { unreadCount: 0 });
		await refreshUnreadCount();
	}

	async function markUnread(roomId: string): Promise<ActionResponse> {
		const result = await actOnRoom("mark_room_unread", roomId);
		if (result.success) {
			patchRoom(roomId, { unreadCount: 1 });
			await refreshUnreadCount();
		}
		return result;
	}

	async function moveRoom(endpoint: RoomEndpoint, roomId: string): Promise<ActionResponse> {
		const result = await actOnRoom(endpoint, roomId);
		if (result.success) {
			// Taken out here instead of loading the list again, which keeps its scroll position.
			rooms.value = rooms.value.filter((room) => room.roomId !== roomId);
			if (openedRoom.value?.roomId === roomId) {
				openedRoom.value = null;
				messages.value = [];
			}
			await refreshUnreadCount();
		}
		return result;
	}

	async function removeMessage(name: string): Promise<ActionResponse> {
		const result = await deleteMessage(name);
		if (result.success) {
			messages.value = messages.value.filter((message) => message._id !== name);
			// The list shows each conversation's last message, which may have been this one.
			await refreshList();
		}
		return result;
	}

	/** Whether the message was stored. When it was not, the user has been told why. */
	async function send(event: SendMessageEvent): Promise<boolean> {
		const { outbox } = host();
		if (outbox) {
			try {
				await outbox.add(event);
				return true;
			} catch (error) {
				console.error("Failed to keep message:", error);
				host().notify(__("This device could not keep the message"), "error");
				return false;
			}
		}
		try {
			const response = await sendMessage({
				room_id: event.roomId,
				content: event.content,
				files: event.files,
				reply_message_id: event.replyMessage?._id,
				subject: event.subject,
			});
			if (!response.success || !response.message) {
				host().notify(response.error || __("Failed to send message"), "error");
				return false;
			}
			if (openedRoom.value?.roomId === event.roomId) addMessage(response.message);
		} catch (error) {
			console.error("Failed to send message:", error);
			host().notify(__("Failed to send message"), "error");
			return false;
		}
		await refreshList();
		return true;
	}

	/** Realtime announces a sent message too, and may do so before the send returns. */
	function addMessage(message: Message): void {
		if (messages.value.some((one) => one._id === message._id)) return;
		messages.value = [...messages.value, message];
	}

	/** Bring the first page up to date and keep the pages loaded after it. */
	async function refreshList(): Promise<void> {
		const request = roomsRequest;
		try {
			const response = await queryRooms(1);
			if (request === roomsRequest) rooms.value = mergeRooms(response.rooms, rooms.value);
		} catch (error) {
			console.error("Failed to refresh rooms:", error);
		}
	}

	async function onNewCommunication(comm: NewCommunication): Promise<void> {
		await Promise.all([refreshList(), refreshUnreadCount()]);
		const roomId = roomIdOf(comm);
		if (openedRoom.value?.roomId !== roomId) return;
		await loadMessages(roomId, 1);
		if (comm.sent_or_received === "Received") await readIfShown();
	}

	async function onResumed(): Promise<void> {
		// Without a user the chat never started: it was opened offline with nothing kept.
		if (!currentUser.value) {
			await load();
			return;
		}
		const roomId = openedRoom.value?.roomId;
		await Promise.all([refreshList(), refreshUnreadCount(), roomId && loadMessages(roomId, 1)]);
		if (currentRoom.value?.unreadCount) await readIfShown();
	}

	async function onQueueChanged(sent?: { roomId: string; message: Message }): Promise<void> {
		// First the message it became, so that it does not vanish in between.
		if (sent && openedRoom.value?.roomId === sent.roomId) addMessage(sent.message);
		await refreshQueue();
		if (sent) await refreshList();
	}

	async function load(): Promise<void> {
		try {
			const asked = getCurrentUser();
			// What the device kept starts the chat at once; the answer corrects it.
			currentUser.value ??= (await recallCurrentUser()) ?? null;
			if (currentUser.value) asked.then((user) => (currentUser.value = user)).catch(() => {});
			else currentUser.value = await asked;
			await Promise.all([reloadRooms(), refreshUnreadCount()]);
		} catch (error) {
			console.error("Chat initialization failed:", error);
		}
	}

	let stopListening: (() => void) | undefined;

	async function initialize(): Promise<void> {
		stopListening = host().listen({
			newCommunication: onNewCommunication,
			resumed: onResumed,
			queueChanged: onQueueChanged,
		});
		await load();
	}

	let searchTimer: ReturnType<typeof setTimeout> | undefined;
	watch(search, () => {
		clearTimeout(searchTimer);
		searchTimer = setTimeout(reloadRooms, SEARCH_DELAY);
	});
	watch([medium, folder, unreadOnly], () => {
		rooms.value = [];
		reloadRooms();
	});

	watch(conversationShown, (shown) => {
		if (shown && currentRoom.value?.unreadCount) readIfShown();
	});

	onBeforeUnmount(() => {
		clearTimeout(searchTimer);
		stopListening?.();
	});

	return {
		currentUser,
		rooms,
		currentRoom,
		messages: shownMessages,
		conversationShown,
		loadingRooms,
		loadingMessages,
		roomsLoaded,
		messagesLoaded,
		search,
		medium,
		folder,
		unreadOnly,
		unreadCounts,
		initialize,
		fetchMoreRooms,
		openRoom,
		refreshRoom,
		fetchOlderMessages,
		send,
		markRead,
		markUnread,
		moveRoom,
		removeMessage,
	};
}
