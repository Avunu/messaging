// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

// The part of frappe's island contract (apps/frappe/ui/island) this app uses. It is JavaScript
// inside frappe and there only in a bench, so its types are written here.
declare module "@framework/ui/island" {
	import type { Component } from "vue";

	/** What the desk hands an island's `mount`. */
	export interface IslandContext {
		host?: Record<string, unknown>;
		props?: Record<string, unknown>;
		styles?: string[];
	}

	export interface IslandHandle {
		update: (props: Record<string, unknown>) => void;
		unmount: () => void;
	}

	export function mountVueIsland(
		el: HTMLElement,
		options: IslandContext & { component: Component },
	): Promise<IslandHandle>;
}
