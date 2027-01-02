<!-- Copyright (c) 2026, Avunu LLC and contributors
For license information, please see license.txt-->

<!-- frappe-nix:begin header -->

<div align="center">

<img src="messaging/public/images/messaging-logo.svg" width="80" alt="">

# Messaging

Chat inbox for email and SMS, Twilio group texts and newsletter merge tags

[![CI](https://github.com/Avunu/messaging/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/Avunu/messaging/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/Avunu/messaging)](https://github.com/Avunu/messaging/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](license.txt)
[![Frappe v16](https://img.shields.io/badge/Frappe-v16-blue)](https://github.com/frappe/frappe/tree/version-16)
[![Documentation](https://img.shields.io/badge/docs-docs.avunu.net-blue)](https://docs.avunu.net/messaging/)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/chat-dark.webp">
  <img src="docs/screenshots/chat-light.webp" alt="The chat view: folders and channels down the left side, SMS and e-mail threads with unread counts, and an SMS conversation with its reply box on the right">
</picture>

</div>

<!-- frappe-nix:end header -->

## Overview

Frappe keeps every e-mail and text message as a Communication, but reading them means opening one record at a time. This app puts them in a chat view: each conversation with a phone number or an e-mail address is a thread, the unanswered ones first, and staff answer from the same screen. It also sends and receives SMS through Twilio, texts whole groups of contacts, and fills in each recipient's name in newsletters.

It is for teams that talk to customers, members or volunteers by text and e-mail from one Frappe site. It needs Frappe v16 and the [newsletter](https://github.com/frappe/newsletter) app. ERPNext is not required.

The documentation's Markdown source is in [`docs/`](docs/README.md).

Full documentation: [docs.avunu.net/messaging/docs/](https://docs.avunu.net/messaging/docs/).

## Features

### Chat view

- **Chat** is a view of Communication and its default: one thread per medium and phone number or e-mail address, unanswered threads first and then the newest, with unread counts and a search across conversations.
- The folders and channels (Email, SMS, Phone) are down the left side with their unread counts. The unread filter, the search and **New Message** head the thread list, and an emblem on each thread's picture shows its channel.
- **New Message** opens the thread with a contact, an e-mail address or a phone number, or an empty one when there is none yet. Nothing is stored until the first message is sent.
- Reply in a rich-text box: Enter sends, Shift+Enter starts a new line, and a message's **Reply** action quotes it. A reply goes out by the thread's medium, as an SMS or as an e-mail with your signature, and marks the message it answers as Replied. An e-mail thread shows the subject, which can be changed: a new subject starts a new e-mail thread. The button beside it moves the message to Frappe's e-mail dialog, for Cc, Bcc, templates or a scheduled send. Files attached in the reply box go with it: in the e-mail, or as an MMS through Twilio. Attachments show in the thread.
- New messages appear as they arrive, without a reload. With push notifications turned on, users also get a browser notification for each message received, even with the tab closed; a click on it opens the conversation.
- A click on a thread's name opens its contact in Frappe's side panel, or offers to create the contact. The panel is read-only; with [Data Steward](https://github.com/Avunu/data_steward) installed the contact can be changed there. Needs Frappe 16.50 or later; before that the contact opens in a new tab.
- Right-click a thread, or open its menu, to see the contact, mark it read or unread, archive it, mark it as spam or delete it. Right-click a message to reply to it, copy its text, see its details, open its Communication or delete it.
- **Inbox**, **Archived** and **Spam** folders. An archived thread returns to the inbox when a new message arrives. Marking an e-mail thread as spam also adds an Email Rule for its sender, so later messages arrive as spam and send no notification.
- The chat follows the desk's light or dark theme.

### The app for phones

- The same chat is at `/messaging` on its own, without the desk, and can be installed on a phone or a computer. On a phone the channels are tabs at the foot of the screen, a conversation fills it, and the Back button or gesture returns to the list.
- Push notifications come from the phone's own system and open the conversation. The icon of the installed app shows the number of unread messages, where the system allows it.
- Without a connection, the app opens with what it last saw: the newest conversations of each list, and the newest 50 messages of each conversation. A message sent then waits on the device, attachments included, and goes out once there is a connection, one time even when the connection fails halfway. Until then it can be sent again or discarded.
- Signing out in the app removes the conversations and your waiting messages from the device. What another user of the same device has waiting stays until they sign in again.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/phone-dark.webp">
  <img src="docs/screenshots/phone-light.webp" width="300" alt="The app on a phone: conversations with their unread counts, a button for a new message, and tabs for the channels at the foot of the screen">
</picture>

### Group members

- The **Email Group** and **Messaging Group** forms list their members with search, subscription status and pages. Add contacts by name, address, number or company, or paste a list of addresses; remove members, or unsubscribe them from an Email Group, one at a time or together. An address whose contact has unsubscribed is added as unsubscribed, even by a user who may not read that contact, so that nobody who opted out is mailed again. Needs Frappe 16.60 or later.

### SMS through Twilio

- Every SMS the site sends, from the chat, a group text or any other app that calls Frappe's `send_sms`, goes through Twilio when **Send via Twilio** is ticked, one recipient at a time, and an SMS Log records who received it. A number Twilio reports as unsubscribed has its contact's SMS consent cleared; one it reports as invalid is marked invalid.
- Texts sent to the Twilio number arrive through a webhook as received Communications, under the name of the contact who owns the number.
- STOP, STOPALL, UNSUBSCRIBE, CANCEL, END and QUIT from a known contact clear their SMS consent and mark them unsubscribed; START, YES and UNSTOP restore it. Each change leaves a comment on the contact.

### Contacts and phone numbers

- Saving a Contact rewrites its phone numbers in E.164 form (using the contact's address country, else the site's), removes duplicate numbers and e-mail addresses, and, with **Enable Phone Number Validation**, checks new and changed numbers with Twilio Lookup and records whether each is valid and its line type (mobile, landline, VoIP and so on). The primary phone and primary mobile then move to valid numbers.
- A **Consented to receive SMS** check on each Contact decides who may receive group texts.
- The **Contact Spreadsheet** report lists contacts in a grid that is edited in place: names, primary e-mail address, mobile and phone, company, designation, salutation, gender, SMS consent and subscription. Each change is saved as it is made, with the same checks as the form. Filter by group, or by who has no address, number or consent; tick several contacts to set a value for all of them or add them to a group.

### Groups, group texts and newsletters

- **Messaging Groups** collect contacts. Add one contact from its form, or many from the Contact list's **Add to Group** action, and every contact can join an "all contacts" group automatically when it is saved.
- A Messaging Group can be linked to an **Email Group**, which then gets each member's primary e-mail address for newsletters; the Email Group's own subscribers stay. Deleting a group asks whether to delete that Email Group too.
- **Group Text Message** texts one or more groups, leaving out the members of other groups, now or at a scheduled time. It goes to each member's primary mobile, if that number is valid and the contact has given SMS consent and has not unsubscribed, and records who received it in a comment.
- Newsletters fill in `{{ first_name }}`, `{{ last_name }}`, `{{ full_name }}`, `{{ company_name }}`, `{{ designation }}`, `{{ gender }}` and `{{ salutation }}` from each recipient's contact.

<!-- frappe-nix:begin compatibility -->

## Compatibility

| Frappe | Branch       |
| ------ | ------------ |
| v16    | `version-16` |

| Requires                                           | Version          |
| -------------------------------------------------- | ---------------- |
| [newsletter](https://github.com/frappe/newsletter) | `>=0.0.1,<1.0.0` |

<!-- frappe-nix:end compatibility -->

<!-- frappe-nix:begin installation -->

## Installation

```bash
bench get-app https://github.com/Avunu/messaging --branch version-16
bench --site <site> install-app messaging
```

<!-- frappe-nix:end installation -->

Until the first release creates the `version-16` branch, install from `develop` instead: `bench get-app https://github.com/Avunu/messaging --branch develop`. The bench needs the newsletter app too (`bench get-app https://github.com/frappe/newsletter --branch version-16`); `install-app` installs it on the site along with this app.

## Configuration

Everything is in **Messaging Settings**:

- **Twilio:** enter the **Account SID**, **Auth Token** and **Twilio Phone Number**, and tick **Send via Twilio**. Without it, SMS goes through Frappe's own **SMS Settings** gateway. In the Twilio console, point the number's incoming-message webhook at `https://<your-site>/api/method/messaging.messaging.api.twilio_webhook.sms` (HTTP POST).
- **Phone numbers:** set the country in **System Settings** (numbers without a country code are read in it) and tick **Enable Phone Number Validation** to check numbers with Twilio Lookup, which Twilio charges for.
- **Groups:** choose a **Messaging Group for All Contacts** to put every contact in one group as it is saved.
- **Push notifications:** tick **Enable Push Notifications**, enter a **VAPID Contact Email** and click **Generate VAPID Keys**. Each user then turns notifications on from the banner in the chat view or the app and allows them in the browser.
- **The app:** open `https://<your-site>/messaging`, or choose **Open as an App** in the chat view's menu. On Android and on a computer, choose **Install App** under **More**. On an iPhone or iPad, tap **Share** in Safari, then **Add to Home Screen**; notifications there need the installed app.
- **Who can use the chat:** it shows every Communication on the site, so it is for **System Manager** and **Inbox User**. An Inbox User can read, reply and delete conversations but not archive them or mark them as spam. See [who can use it](docs/chat.md#who-can-use-it).
- **Group texts and Messaging Groups:** **System Manager**, **Newsletter Manager** and **Marketing Manager**.

## How It Works

- Installing the app adds a **Chat** view to Frappe's list of views and makes it Communication's default view, through property setters that `bench migrate` restores. The desk bundle, built with Vite, mounts a Vue app on [Advanced Chat](https://www.npmjs.com/package/@advanced-chat/components) with a frappe-ui editor for replies.
- The app at `/messaging` is a website page (`messaging/www/messaging`) with the same Vue components. What they need from their surroundings, such as calls to the server and notices, comes from a host object, one for the desk and one for the app, so a change to the chat reaches both.
- The view reads and writes through the whitelisted functions in `messaging.messaging.api.chat`, which check that the user may read, write or delete every Communication. Threads are grouped by medium and phone number or e-mail address, so a thread's ID looks like `SMS:+15551234567` or `Email:user@example.com`.
- After each Communication is inserted, the app publishes a realtime event to users who can read Communications, and for a received one queues a Web Push notification to every subscribed user who may read it.
- SMS sending is the `send_sms` hook (`messaging.messaging.api.twilio_sms`). The webhook (`messaging.messaging.api.twilio_webhook.sms`) is open to Guest, as Twilio calls it without a session, and accepts only a POST with a valid `X-Twilio-Signature` for the configured auth token.
- `extend_doctype_class` extends Contact (numbers, consent and groups), Contact Phone and the newsletter app's Newsletter (merge tags, rendered in Frappe's sandboxed Jinja with the contact's fields as values).
- The Contact Spreadsheet is a script report that saves each cell through the Contact document (`messaging.messaging.report.contact_spreadsheet`), so only contacts the user may read are listed and only those they may write change.
- A scheduler job sends scheduled group texts when their time comes.

- On Frappe 16.60 and later, the Email Group and Messaging Group forms show a members editor, a Vue island (`islands/`) that `bench build` compiles with the bench's own Frappe. On an older version, or when it was not built, the forms keep Frappe's fields.

[The chat view](docs/chat.md) describes the API and the front end in more detail.

## Limitations

- Twilio is the only SMS provider built in. With **Send via Twilio** off, SMS goes through Frappe's SMS Settings gateway, which reports no per-recipient result; incoming SMS needs Twilio's webhook either way.
- Group texts reach only numbers Twilio Lookup has marked valid, so **Enable Phone Number Validation** must be on, and each contact needs a primary mobile and SMS consent.
- The chat shows every Communication on the site and has no per-user or per-team inboxes; users who may not read all Communications cannot open it.
- Files go out by text message only with **Send via Twilio** on, at most 10 files and 5 MB a message. They go as MMS; a message to a number that cannot receive MMS fails and shows as failed in the chat. Twilio fetches them from the site, so the site must be reachable from the internet; each link is signed and ends after 24 hours.
- The chat is built on a release candidate of Advanced Chat 3, pinned to an exact version.
- The thread list is built from every Communication that matches the filter each time it loads, so it slows down on a site with a very large number of them.
- Push notifications need a browser that supports Web Push, outside its private windows, and a site served over HTTPS. So do installing the app and using it offline.
- Offline, the app sends messages and shows what it has kept. Archiving, deleting, searching all conversations and opening attachments need a connection. On iPhones and iPads, and in Firefox, waiting messages go out when the app is opened again, as those browsers have no background sync.
- The conversations kept for offline use are on the device unencrypted, as far as the browser and the device do not encrypt them. They stay until the user signs out in the app.
- Merge tags work in e-mail newsletters only. Group texts are sent as written, the same text to every recipient.
- The webhook rebuilds its URL from Cloudflare's `Cf-Visitor` header to check the signature. Behind another proxy that ends TLS, make sure the site sees the `https` URL Twilio called, or signatures will not match.

<!-- frappe-nix:begin support -->

## Support

- Documentation: [docs.avunu.net/messaging/](https://docs.avunu.net/messaging/)
- Bug reports and questions: [GitHub issues](https://github.com/Avunu/messaging/issues)
- E-mail: <mail@avunu.net>

<!-- frappe-nix:end support -->

<!-- frappe-nix:begin development -->

## Development

```bash
nix develop        # or: direnv allow
prek install       # the git hooks CI runs
frappe-test        # the tests, the way CI runs them
```

The managed files, checks and release flow are described in the [app standards documentation](https://docs.avunu.net/frappe-nix/docs/app-standards/).

<!-- frappe-nix:end development -->

The front end, the build and the API are described in [the chat view](docs/chat.md).

<!-- frappe-nix:begin license -->

## License

MIT, Copyright (c) 2023–present Avunu LLC → [license.txt](license.txt)

<!-- frappe-nix:end license -->
