// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

// The island public/js/group_members.js mounts on the Email Group and Messaging Group forms.
import { mountVueIsland, type IslandContext } from "@framework/ui/island";
import GroupMembers from "./GroupMembers.vue";

export const mount = (el: HTMLElement, context: IslandContext) =>
	mountVueIsland(el, { ...context, component: GroupMembers });
