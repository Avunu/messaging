# Messaging Chat Interface

A modern, chat-like messaging interface for Frappe Communications, built on [Advanced Chat](https://www.npmjs.com/package/@advanced-chat/components).

## Features

- **Unified Inbox**: View all Email and SMS communications in one chat-like interface
- **Real-time Updates**: Messages update in real-time using Frappe's realtime system
- **Dark Mode Support**: Automatically adapts to Frappe's theme settings
- **Contact Integration**: Opens the contact in Frappe's side panel, or creates one
- **File Attachments**: See the files of a conversation, and send files by email or MMS
- **Context Menus**: Right-click a conversation or a message for what can be done with it
- **Folders**: Inbox, Archived and Spam
- **Search**: Search across all conversations
- **Channels**: Email, SMS and Phone, each with its unread count and an emblem on its conversations
- **Unread Filter**: Show only conversations with unread messages
- **App**: The same chat at `/messaging`, which can be installed and works offline (see [the app](#the-app))
- **New Message**: Open the conversation with a contact, an address or a number, new or not

## Architecture

### Backend (Python)

The backend API is located in `messaging/messaging/api/chat/`:

- **`types.py`**: TypedDict definitions of the rooms and messages the endpoints return
- **`attachments.py`**: The files of a message: checking, attaching and serving them
- **`push.py`**: Push subscriptions and notifications
- **`messaging/portal.py`**, outside that folder: the app's page, its session and its service worker
- **`api.py`**: Whitelist API endpoints using Frappe Query Builder
  - `get_rooms()`: Get conversation threads (grouped by sender/recipient)
  - `get_room()`: Get the conversation with one address or number, which may have no messages yet
  - `search_recipients()`: Find the addresses and numbers of contacts
  - `get_messages()`: Get messages for a specific conversation
  - `send_message()`: Send email or SMS messages
  - `mark_messages_seen()`: Mark messages as read
  - `get_current_user()`: Get current user info for chat
  - `search_rooms()`: Search conversations
  - `get_unread_count()`, `get_unread_counts()`: Count the unread messages, in total or by medium
  - `mark_room_unread()`: Mark the newest received message of a conversation as unread
  - `archive_room()`, `unarchive_room()`: Move a conversation out of the inbox, or back
  - `mark_room_spam()`, `unmark_room_spam()`: Move a conversation to Spam, or back
  - `delete_room()`, `delete_message()`: Delete a conversation or one message

### Frontend (TypeScript/Vue)

The frontend is located in `messaging/public/js/chat/`:

- **`types.ts`**: TypeScript interfaces of the endpoints' rooms and messages
- **`api.ts`**: Typed API client for backend calls
- **`useChat.ts`**: Vue composable for state management
- **`adapter.ts`**: Maps those to the component library's models; a change in its data model stays here
- **`actions.ts`**: The actions of a conversation and of a message, for the menus
- **`ChatView.vue`**: The view: what is shown, and the actions
- **`ChannelRail.vue`**, **`ListHeader.vue`**: The folders and channels, and the head of the conversation list
- **`NewChat.vue`**: Who a new message goes to
- **`ChatFooter.vue`**: The reply box, with the subject of an e-mail
- **`channels.ts`**: The folders and channels, and the channel a typed address belongs to
- **`host.ts`**: What the chat needs from the page around it. Nothing else here may name `frappe`
- **`desk.ts`**: The desk's host: Frappe's calls, side panel, contact quick entry and e-mail dialog
- **`TabBar.vue`**: The channels as tabs, on a phone
- **`ChatWindow.vue`**: The conversations and messages, from Advanced Chat's components
- **`ContextMenu.vue`**: The menu of a right-click or a menu button
- **`pushNotifications.ts`**: Push notifications, in the page. `sw-messaging.js` is only there for browsers that registered the service worker at its old address
- **`theme.ts`**: The desk's colours and translations for the components
- **`bundle.ts`**: Frappe view integration

The app around it is in `messaging/public/js/portal/`:

- **`App.vue`**, **`Sheet.vue`**, **`ContactForm.vue`**: Notices, the **More** menu and the contact form
- **`host.ts`**: The app's host
- **`server.ts`**: Calls to the server, telling a refusal from no answer
- **`db.ts`**, **`kept.ts`**: What is kept on the device, in IndexedDB, and how it answers a call offline
- **`outbox.ts`**: Sends the messages that wait
- **`worker.ts`**: The service worker, for the app and the desk

## Installation

The chat interface is included with the messaging app. After installing:

```bash
cd frappe-bench
bench --site yoursite install-app messaging
bench build --app messaging
bench migrate
```

## Who can use it

The chat shows every Communication on the site, so it is for users whose role can read all of
them, not only their own:

- **System Manager** can do everything.
- **Inbox User** can read conversations (which marks them seen), send messages and delete
  conversations, but not archive them or mark them as spam: both change the messages, which
  needs write permission on Communication.
- Other users, Website Users among them, are refused. New-message notifications, live and
  push, reach only the users who can read the conversations.

## Usage

1. Navigate to **Communication** in Frappe desk
2. The default view is now the Chat interface; the view switcher offers it as **Chat View**
3. Click a channel on the left to show only Email, SMS or Phone, and again to show all
4. Click a conversation to view and reply to messages
5. Use the **New Message** button above the list to start a conversation
6. Click the name above a conversation to see its contact

## Configuration

No additional configuration is required. The chat interface uses existing Frappe Communication and SMS settings.

## API Reference

### get_rooms

```python
get_rooms(
    page: int = 1,
    limit: int = 20,
    search: str = "",
    medium: str = "All",
    folder: "All" | "Inbox" | "Archived" | "Spam" = "All",
    unread: bool = False
) -> RoomsResponse
```

### get_room

```python
get_room(room_id: str) -> Room
```

Returns the conversation with one address or number, in any folder. With no messages yet it comes
without a `lastMessage`, and nothing is stored. A number may be typed in the national form of the
country in **System Settings**; the room's ID has it in E.164.

### get_messages

```python
get_messages(
    room_id: str,
    page: int = 1,
    limit: int = 50,
    before_id: str = ""
) -> MessagesResponse
```

### send_message

```python
send_message(
    room_id: str,
    content: str,
    files: list[dict] | None = None,  # each {"url": …}, from upload_file
    reply_message_id: str = "",
    subject: str = "",
    client_id: str = ""
) -> SendMessageResponse
```

`client_id` is the sender's own ID for the message, such as a UUID. Sending the same one again sends
nothing and returns the message it was sent as, so a client that lost the answer can safely repeat
the call.

A `subject` that is not the conversation's own, apart from `Re:` and `Fwd:`, sends the e-mail as a new
thread, with nothing quoted, unless `reply_message_id` names the message it answers. The message an
e-mail answers is quoted in the markup Gmail uses, so that mail clients fold it away.

The reply box uploads each file with frappe's `upload_file`, as a private File, before it sends the
message. The user must be able to read every file they send. An email carries the files. A text
message needs **Send via Twilio**, takes at most 10 files and 5 MB, and gives Twilio a signed link to
each file (`attachments.download`) that works for 24 hours.

## Push notifications

The service worker, `/messaging/sw.js`, serves both the desk and the app, so a browser that has used
both gets each notification once. `messaging/portal.py` answers for that address with an import of the
worker's bundle. Its scope is `/messaging`: it controls the app's page and none of the desk's.

A Push Subscription has **Opens In**, set to where the user turned notifications on, or to the app
once it is installed. A click on a notification asks the open tabs of that place, one after the other,
to show the conversation; when none answers, it opens `/desk/communication/view/chat#room=<room id>`
or `/messaging#room=<room id>`. When the browser replaces a subscription, the chat gives the server the
new one the next time it opens.

## The app

`/messaging` sends a visitor who is not signed in to `/login` and back, and refuses a user who may not
[use the chat](#who-can-use-it). The page needs HTTPS for everything below, or `localhost`.

- **Opening offline**: the service worker keeps the page and its bundles. It asks the server first and
  shows the kept page when there is no answer within 4 seconds.
- **Reading offline**: each answer of a reading endpoint is kept in IndexedDB under the user's name, and
  the newest 50 messages of each listed conversation are fetched ahead. A kept answer shows at once
  while the server is asked.
- **Sending**: every message goes through the outbox, online too. It leaves the outbox when the server
  has stored it, which `client_id` above makes safe to repeat. A message the server refuses stays,
  marked as failed, until the user sends it again or discards it. Where the browser has Background
  Sync, the service worker sends what waits after the app was closed.
- **Signing out** in the app removes what was kept and the user's own waiting messages, after a
  question when there are any. Another user's stay, to be sent once they sign in again. Finding at the
  next visit that the session has ended removes what was kept, and no waiting messages.

## Room ID Format

Room IDs follow the pattern: `{medium}:{identifier}[:ref_dt:ref_name]`

Examples:

- `SMS:+15551234567` - SMS conversation with a phone number
- `Email:user@example.com` - Email thread with an email address
- `Email:user@example.com:Lead:LEAD-00001` - Email linked to a Lead

## Type Definitions

See `messaging/messaging/api/chat/types.py` for Python types and `messaging/public/js/chat/types.ts` for TypeScript interfaces.

## Development

### Building

```bash
cd frappe-bench/apps/messaging
pnpm install
bench build --app messaging
```

### Type Checking

```bash
pnpm typecheck
```

### Watch Mode

```bash
pnpm watch
```

## Contributing

Contributions are welcome! Please ensure:

1. Python code uses type annotations
2. TypeScript code is properly typed
3. Use Frappe Query Builder for all database operations
4. Keep Advanced Chat's data model behind `adapter.ts`
