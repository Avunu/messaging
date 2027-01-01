// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

/** The standalone app at /messaging: the desk's chat in a page that a phone can install. */

// First: the chat's modules translate their labels as they load.
import { boot } from "./boot";

// Stylesheets next: the chat's own components restyle what these reset.
import "@advanced-chat/components/styles";
import "frappe-ui/style.css";
import "./portal.css";

import { AdvancedChatPlugin } from "@advanced-chat/components";
import { createApp } from "vue";
import { setHost } from "../chat/host";
import { listenForNotificationClicks, registerServiceWorker } from "../chat/pushNotifications";
import { chatStrings } from "../chat/theme";
import App from "./App.vue";
import { portalHost } from "./host";
import { tidy } from "./kept";

const dark = window.matchMedia("(prefers-color-scheme: dark)");

/** The user's desk theme, where the chat looks for it, and around the page on a phone. */
function applyTheme(): void {
	const isDark = boot.theme === "Dark" || (boot.theme === "Automatic" && dark.matches);
	document.documentElement.dataset.theme = isDark ? "dark" : "light";
	document
		.querySelector('meta[name="theme-color"]')
		?.setAttribute("content", getComputedStyle(document.body).backgroundColor);
}

/** iOS lays its keyboard over the page instead of making the page smaller. */
function fitToKeyboard(): void {
	const view = window.visualViewport;
	if (!view) return;
	document.documentElement.style.setProperty("--portal-height", `${view.height}px`);
	window.scrollTo(0, 0);
}

/** Has the worker keep this page and its bundles, which opens it offline. */
async function keepPage(): Promise<void> {
	const registration = await registerServiceWorker();
	if (!registration) return;
	const { active } = await navigator.serviceWorker.ready;
	if (navigator.onLine) active?.postMessage({ type: "MESSAGING_KEEP_PAGE", assets: boot.assets });
}

setHost(portalHost);
applyTheme();
dark.addEventListener("change", applyTheme);
window.visualViewport?.addEventListener("resize", fitToKeyboard);
fitToKeyboard();
listenForNotificationClicks();

createApp(App)
	.use(AdvancedChatPlugin({ localization: "en", strings: chatStrings() }))
	.mount("#app");

void tidy(boot.user);
void keepPage();
// Asks the browser not to clear what is kept when the device runs low on space.
void navigator.storage?.persist?.().catch(() => false);
