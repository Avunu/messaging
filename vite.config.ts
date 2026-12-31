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

export default defineConfig({
	// Where frappe serves outDir from. The fonts the stylesheet names are loaded by it.
	base: "/assets/messaging/dist/",
	plugins: [
		vue(),
		Icons({
			compiler: "vue3",
		}),
	],
	build: {
		// Use rollupOptions for more control over output
		rollupOptions: {
			input: path.resolve(__dirname, "messaging/public/js/chat/bundle.ts"),
			output: {
				// Use hash in filename for cache busting (mimics esbuild's [name].[hash] pattern)
				entryFileNames: "js/chat.bundle.[hash].js",
				assetFileNames: "css/chat.bundle.[hash].[ext]",
				// A plain IIFE: the bundle registers itself on `frappe` and exports nothing. With
				// `exports: "named"`, rolldown (Vite 8) writes a reference to an undefined `exports`
				// at the top of the IIFE, which throws in the browser before the view registers.
				format: "iife",
				inlineDynamicImports: true,
			},
		},
		// Output to dist folder (similar to frappe_editor)
		outDir: "messaging/public/dist",
		// The islands build (scripts/build-islands.mjs) writes in here too. A watched rebuild of this
		// bundle must not take them away.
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
});
