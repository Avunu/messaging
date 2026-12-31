# Messaging Chat Interface

A modern, chat-like messaging interface for Frappe Communications, built on [Advanced Chat](https://www.npmjs.com/package/@advanced-chat/components).

## Features

- **Unified Inbox**: View all Email and SMS communications in one chat-like interface
- **Real-time Updates**: Messages update in real-time using Frappe's realtime system
- **Dark Mode Support**: Automatically adapts to Frappe's theme settings
- **Contact Integration**: Links to Frappe Contact records for quick access
- **Reference Documents**: View and link to related Frappe documents
- **File Attachments**: See the files of a conversation, and send files by email or MMS
- **Context Menus**: Right-click a conversation or a message for what can be done with it
- **Folders**: Inbox, Archived and Spam
- **Search**: Search across all conversations
- **Medium Filter**: Filter by Email, SMS, or all messages

## Architecture

### Backend (Python)

The backend API is located in `messaging/messaging/api/chat/`:

- **`types.py`**: TypedDict definitions of the rooms and messages the endpoints return
- **`attachments.py`**: The files of a message: checking, attaching and serving them
- **`push.py`**: Push subscriptions and notifications
- **`api.py`**: Whitelist API endpoints using Frappe Query Builder
  - `get_rooms()`: Get conversation threads (grouped by sender/recipient)
  - `get_messages()`: Get messages for a specific conversation
  - `send_message()`: Send email or SMS messages
  - `mark_messages_seen()`: Mark messages as read
  - `get_current_user()`: Get current user info for chat
  - `search_rooms()`: Search conversations
  - `get_unread_count()`: Get total unread message count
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
- **`ChatView.vue`**: The view: folders, filters, actions and panels
- **`ChatWindow.vue`**: The conversations and messages, from Advanced Chat's components
- **`ContextMenu.vue`**: The right-click menu
- **`pushNotifications.ts`**, **`sw-messaging.js`**: Push notifications, in the page and in its service worker
- **`theme.ts`**: The desk's colours and translations for the components
- **`bundle.ts`**: Frappe view integration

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
3. Use the medium filter to show Email, SMS, or all messages
4. Click a conversation to view and reply to messages
5. Use the "New Message" button to start a new conversation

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
    folder: "All" | "Inbox" | "Archived" | "Spam" = "All"
) -> RoomsResponse
```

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
    subject: str = ""
) -> SendMessageResponse
```

The reply box uploads each file with frappe's `upload_file`, as a private File, before it sends the
message. The user must be able to read every file they send. An email carries the files. A text
message needs **Send via Twilio**, takes at most 10 files and 5 MB, and gives Twilio a signed link to
each file (`attachments.download`) that works for 24 hours.

## Push notifications

The service worker, `sw-messaging.js`, is registered with the scope it gets by default, the folder it
is served from. It controls no page, and needs none to receive push messages. A click on a
notification asks the open desk tabs, one after the other, to show the conversation; when none
answers, it opens `/desk/communication/view/chat#room=<room id>`. When the browser replaces a
subscription, the chat gives the server the new one the next time it opens.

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
