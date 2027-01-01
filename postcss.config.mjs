// PostCSS config for Tailwind CSS processing
// Scopes all Tailwind output under .messaging-chat-root to avoid polluting Frappe desk styles
// The standalone app's page (public/js/portal) has no other styles to keep clear of, so its are not scoped.
import { createRequire } from "node:module";
import tailwindcssNesting from "@tailwindcss/nesting";
import postcssPrefixSelector from "postcss-prefix-selector";
import autoprefixer from "autoprefixer";
import cssnano from "cssnano";

// Tailwind is frappe-ui's peer dependency (tailwindcss >=3.4.2 <4), not a direct one of this app,
// so resolve its PostCSS plugin from frappe-ui's own install. frappe-ui's preset (tailwind.config.js)
// is resolved the same way.
const requireFromFrappeUI = createRequire(import.meta.resolve("frappe-ui"));
const tailwindcss = requireFromFrappeUI("tailwindcss");

const isScoped = process.env.MESSAGING_TARGET !== "messaging-portal";

export default {
	plugins: [
		tailwindcssNesting,
		tailwindcss,
		autoprefixer,
		isScoped &&
			postcssPrefixSelector({
				// :where() adds no specificity: Tailwind's element resets (button, select) would
				// otherwise outrank the single-class rules of the chat's own components.
				prefix: ":where(.messaging-chat-root)",
				transform: function (prefix, selector, _prefixedSelector) {
					// Don't prefix selectors for popovers/dropdowns that render outside the root
					if (
						selector.startsWith("#frappeui-popper-root") ||
						selector.startsWith("[data-tippy-root]") ||
						selector.includes("[data-headlessui-") ||
						selector.includes("[data-reka-")
					) {
						return selector;
					}

					// Popover content also needs to match without the prefix
					const popoverSelectors = [
						":where(#frappeui-popper-root) " + selector,
						":where([data-tippy-root]) " + selector,
						":where([data-reka-popper-content-wrapper]) " + selector,
					];

					return [prefix + " " + selector, ...popoverSelectors].join(", ");
				},
			}),
		cssnano,
	].filter(Boolean),
};
