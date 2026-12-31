// Copyright (c) 2026, Avunu LLC and contributors
// For license information, please see license.txt

// Builds this app's desk islands (islands/src) with the bench's own frappe.
//
// Frappe 16.60 and later mount an app's Vue components on desk forms as "islands", and ship the
// build for them in apps/frappe/ui. This runs that build from the bench instead of depending on
// it by a `link:` path, so the app installs the same way inside a bench and outside one. Outside
// a bench, and on an older frappe, there is nothing to build with and nothing to mount the
// result; it says so and stops, and the forms keep frappe's own fields.
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import process from "node:process";
import { fileURLToPath, pathToFileURL } from "node:url";

const appDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const root = path.join(appDir, "islands");

// The bench this app is in. apps/<app> may be a link, so the path it was reached by comes first.
const benchDirs = [
	process.env.FRAPPE_BENCH_ROOT,
	path.resolve(process.env.PWD || process.cwd(), "../.."),
	path.resolve(appDir, "../.."),
];
const uiOf = (bench) => path.join(bench, "apps/frappe/ui");
const presetOf = (bench) => path.join(uiOf(bench), "vite/island/index.js");
const bench = benchDirs.find((dir) => dir && fs.existsSync(presetOf(dir)));

/**
 * Frappe's build loads these from the island root. The app's `typescript` is the native 7 build,
 * without the API the Vue compiler reads types with, and Tailwind is frappe-ui's dependency, not
 * the app's (postcss.config.mjs), so each is linked to the copy the rest of the app builds with.
 */
function linkTools() {
	const require = createRequire(import.meta.url);
	const fromFrappeUI = createRequire(import.meta.resolve("frappe-ui"));
	const tools = {
		typescript: require.resolve("typescript5/package.json"),
		tailwindcss: fromFrappeUI.resolve("tailwindcss/package.json"),
	};
	const modules = path.join(root, "node_modules");
	fs.mkdirSync(modules, { recursive: true });
	for (const [name, manifest] of Object.entries(tools)) {
		const link = path.join(modules, name);
		fs.rmSync(link, { force: true, recursive: true });
		fs.symlinkSync(path.dirname(manifest), link, "dir");
	}
}

/** The mount contract an island imports is source inside the bench's frappe. */
const mountContract = {
	name: "messaging-framework-ui",
	enforce: "pre",
	resolveId: (source) =>
		source === "@framework/ui/island" ? path.join(uiOf(bench), "island/index.js") : null,
};

if (bench) {
	linkTools();
	// buildIslands looks for the bench above the root's real path, which a linked app is not in.
	process.env.FRAPPE_BENCH_ROOT = bench;
	const { buildIslands } = await import(pathToFileURL(presetOf(bench)).href);
	await buildIslands({
		app: "messaging",
		root,
		entries: { "messaging.group_members": "src/group_members/index.ts" },
		plugins: [mountContract],
		production: !process.argv.includes("--development"),
	});
} else {
	console.log("build-islands: no bench with Frappe 16.60 or later here; skipped");
}
