// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The chat's icons, from lucide as the desk's are, in the bundle: the app has no icon sprite. */

import archive from "~icons/lucide/archive?raw";
import archiveRestore from "~icons/lucide/archive-restore?raw";
import bell from "~icons/lucide/bell?raw";
import bellOff from "~icons/lucide/bell-off?raw";
import chevronDown from "~icons/lucide/chevron-down?raw";
import cloudOff from "~icons/lucide/cloud-off?raw";
import contact from "~icons/lucide/contact?raw";
import copy from "~icons/lucide/copy?raw";
import download from "~icons/lucide/download?raw";
import ellipsis from "~icons/lucide/ellipsis?raw";
import externalLink from "~icons/lucide/external-link?raw";
import inbox from "~icons/lucide/inbox?raw";
import info from "~icons/lucide/info?raw";
import layoutGrid from "~icons/lucide/layout-grid?raw";
import listFilter from "~icons/lucide/list-filter?raw";
import logOut from "~icons/lucide/log-out?raw";
import mail from "~icons/lucide/mail?raw";
import mailOpen from "~icons/lucide/mail-open?raw";
import maximize2 from "~icons/lucide/maximize-2?raw";
import messageSquare from "~icons/lucide/message-square?raw";
import phone from "~icons/lucide/phone?raw";
import reply from "~icons/lucide/reply?raw";
import rotateCw from "~icons/lucide/rotate-cw?raw";
import search from "~icons/lucide/search?raw";
import shieldAlert from "~icons/lucide/shield-alert?raw";
import shieldCheck from "~icons/lucide/shield-check?raw";
import squarePen from "~icons/lucide/square-pen?raw";
import trash2 from "~icons/lucide/trash-2?raw";
import userPlus from "~icons/lucide/user-plus?raw";
import x from "~icons/lucide/x?raw";

const ICONS = {
	archive,
	"archive-restore": archiveRestore,
	bell,
	"bell-off": bellOff,
	"chevron-down": chevronDown,
	"cloud-off": cloudOff,
	contact,
	copy,
	download,
	ellipsis,
	"external-link": externalLink,
	inbox,
	info,
	"layout-grid": layoutGrid,
	"list-filter": listFilter,
	"log-out": logOut,
	mail,
	"mail-open": mailOpen,
	"maximize-2": maximize2,
	"message-square": messageSquare,
	phone,
	reply,
	"rotate-cw": rotateCw,
	search,
	"shield-alert": shieldAlert,
	"shield-check": shieldCheck,
	"square-pen": squarePen,
	"trash-2": trash2,
	"user-plus": userPlus,
	x,
};

export type IconName = keyof typeof ICONS;

/** An icon's markup, in the colour of the text around it. */
export function icon(name: IconName, size: "sm" | "md" = "sm"): string {
	const pixels = size === "sm" ? 16 : 20;
	return ICONS[name]
		.replace("<svg ", `<svg class="chat-icon" aria-hidden="true" `)
		.replace(/width="[^"]*"/, `width="${pixels}"`)
		.replace(/height="[^"]*"/, `height="${pixels}"`)
		.replaceAll('stroke-width="2"', 'stroke-width="1.5"');
}
