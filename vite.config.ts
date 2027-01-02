// Copyright (c) 2025, Avunu LLC
// License: MIT. See license.txt

import { createRequire } from "node:module";
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { registerTS } from "vue/compiler-sfc";
import path from "path";
import Icons from "unplugin-icons/vite";

// compiler-sfc resolves types that `defineProps<T>()` imports (frappe-ui's components do) with
// TypeScript's JS API. The app's `typescript` is the native 7 build, which has none, so point it
// at the TypeScript 5 alias, as scripts/vue-tsc.cjs does.
registerTS(() => createRequire(import.meta.url)("typescript5"));

/** What one run of Vite builds: `vite build --mode <name>`, and the desk's chat without a mode. */
interface Target {
	entry: string;
	bundle: string;
	/** Under public/dist, each with a manifest of its own for scripts/vite-register.mjs. */
	outDir: string;
}

const DESK: Target = { entry: "chat/bundle.ts", bundle: "chat", outDir: "" };
const TARGETS: Record<string, Target> = {
	// The standalone app at /messaging, and the service worker it shares with the desk.
	portal: { entry: "portal/main.ts", bundle: "messaging-portal", outDir: "portal" },
	worker: { entry: "portal/worker.ts", bundle: "messaging-worker", outDir: "worker" },
};

export default defineConfig(({ mode }) => {
	const { entry, bundle, outDir } = TARGETS[mode] ?? DESK;
	// postcss.config.mjs scopes the styles for the desk only.
	process.env.MESSAGING_TARGET = bundle;

	return {
		// Where frappe serves outDir from. The fonts the stylesheet names are loaded by it.
		base: path.posix.join("/assets/messaging/dist/", outDir, "/"),
		plugins: [
			vue(),
			Icons({
				compiler: "vue3",
			}),
		],
		build: {
			// Use rollupOptions for more control over output
			rollupOptions: {
				input: path.resolve(__dirname, "messaging/public/js", entry),
				output: {
					// Use hash in filename for cache busting (mimics esbuild's [name].[hash] pattern)
					entryFileNames: `js/${bundle}.bundle.[hash].js`,
					assetFileNames: `css/${bundle}.bundle.[hash].[ext]`,
					// A plain IIFE: the bundle registers itself on `frappe` and exports nothing. With
					// `exports: "named"`, rolldown (Vite 8) writes a reference to an undefined `exports`
					// at the top of the IIFE, which throws in the browser before the view registers.
					format: "iife",
					inlineDynamicImports: true,
				},
			},
			// Output to dist folder (similar to frappe_editor)
			outDir: path.join("messaging/public/dist", outDir),
			// The desk's build comes first and clears the folder for the others, and for the islands
			// (scripts/build-islands.mjs). A watched rebuild of it must not take them away.
			emptyOutDir: !process.argv.includes("--watch"),
			minify: true,
			target: "es2020",
			sourcemap: true,
			// Extract CSS into separate file (don't inline into JS)
			cssCodeSplit: false,
			// Generate manifest.json for asset mapping
			manifest: true,
		},
		resolve: {
			alias: {
				"@": path.resolve(__dirname, "messaging/public/js"),
				vue: "vue/dist/vue.esm-bundler.js",
			},
		},
		define: {
			"process.env.NODE_ENV": JSON.stringify(process.env.NODE_ENV || "production"),
			__VUE_OPTIONS_API__: true,
			__VUE_PROD_DEVTOOLS__: false,
			__VUE_PROD_HYDRATION_MISMATCH_DETAILS__: false,
		},
		optimizeDeps: {
			include: ["vue", "frappe-ui"],
		},
	};
});
