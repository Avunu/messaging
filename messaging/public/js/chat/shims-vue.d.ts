// Copyright (c) 2025, Avunu LLC
// License: MIT. See license.txt

/**
 * Vue component type declarations for TypeScript.
 */

declare module "*.vue" {
	import type { DefineComponent } from "vue";
	const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, unknown>;
	export default component;
}
