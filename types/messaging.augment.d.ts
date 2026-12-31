// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

// What this app adds to frappe's desk namespaces. frappe's own globals come from frappe-types;
// nothing here redeclares them.

import type { ListFactoryViewOptions } from "frappe-types";

/** What frappe.ui.mount_island returns: the mounted island's own handle and when it is ready. */
interface MountedIsland {
	update: (props: object) => void;
	unmount: () => void;
	ready: Promise<unknown>;
}

declare module "frappe-types" {
	interface Frappe {
		// app-owned: set once public/js/group_members.js has registered its form events
		messaging_group_members?: boolean;
	}

	interface FrappeUiNamespace {
		// frappe 16.60 and later (public/js/frappe/ui/island/loader.js); absent before
		mount_island?: (name: string, el: HTMLElement, props?: object) => MountedIsland;
	}

	interface FrappeBoot {
		// frappe 16.60 and later: the islands the site's apps built
		ui_islands?: string[];
	}

	interface FrappeViewsNamespace {
		// app-owned: the Chat list view class chat/bundle.ts sets, routed as `communication/view/chat` (typed by its constructor, so desk scripts need not load the bundle's sources)
		ChatView?: new (opts: ListFactoryViewOptions) => object;
	}

	interface FrappeViewModes {
		// app-owned: the Chat view mode chat/bundle.ts adds to frappe.views.view_modes and the view switcher
		Chat: true;
	}

	interface FrappeGenerateRouteDocViews {
		// app-owned: the Chat doc_view chat/bundle.ts's generate_route wrapper routes to `<doctype>/view/chat`
		Chat: true;
	}
}
