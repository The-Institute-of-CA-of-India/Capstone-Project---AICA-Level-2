/**
 * @fileoverview Cross-browser MV3 build script (Chrome + Firefox).
 * Vite programmatic API se har entry point ko bundle karta hai, manifests copy karta hai,
 * aur icons generate karta hai taaki dist/chrome aur dist/firefox seedha load ho sakein.
 */
import { build } from "vite";
import { mkdir, cp, readFile, writeFile, rm } from "node:fs/promises";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(__dirname, "..");
const DIST = resolve(ROOT, "dist");

const ENTRIES = [
  { name: "background", input: resolve(ROOT, "src/background/index.ts"), format: "es" },
  { name: "whatsapp", input: resolve(ROOT, "src/whatsapp/index.ts"), format: "iife" },
  { name: "deadline-watcher", input: resolve(ROOT, "src/deadline-watcher/index.ts"), format: "iife" },
  { name: "popup", input: resolve(ROOT, "src/popup/index.ts"), format: "es" },
];

const BUILD_ID = JSON.stringify(Date.now().toString(36));

async function main() {
  await rm(DIST, { recursive: true, force: true });
  const stageDir = resolve(DIST, "_stage");
  await mkdir(stageDir, { recursive: true });

  for (const entry of ENTRIES) {
    await build({
      configFile: false,
      logLevel: "silent",
      define: { __BUILD_ID__: BUILD_ID },
      resolve: {
        alias: {
          "@shared": resolve(ROOT, "src/shared"),
          "@crypto": resolve(ROOT, "src/crypto"),
          "@storage": resolve(ROOT, "src/storage"),
          "@analyzer": resolve(ROOT, "src/analyzer"),
        },
      },
      build: {
        outDir: stageDir,
        emptyOutDir: false,
        sourcemap: false,
        minify: "esbuild",
        lib: {
          entry: entry.input,
          name: entry.name.replace(/-/g, "_"),
          formats: [entry.format],
          fileName: () => `${entry.name}.js`,
        },
        rollupOptions: {
          output: {
            inlineDynamicImports: true,
          },
        },
      },
    });
  }

  // Popup HTML & CSS copy karein
  const popupHtml = await readFile(resolve(ROOT, "src/popup/popup.html"), "utf8");
  const popupCss = await readFile(resolve(ROOT, "src/popup/popup.css"), "utf8");
  await writeFile(resolve(stageDir, "popup.html"), popupHtml, "utf8");
  await writeFile(resolve(stageDir, "popup.css"), popupCss, "utf8");

  await cp(resolve(ROOT, "src/popup/assets"), resolve(stageDir, "assets"), { recursive: true });

  const iconsDir = resolve(stageDir, "icons");
  await mkdir(iconsDir, { recursive: true });
  // Icon ab src/icons se aate hain (SVG se render kiye hue), solid placeholder nahi
  for (const size of [16, 48, 128]) {
    await cp(resolve(ROOT, `src/icons/icon${size}.png`), resolve(iconsDir, `icon${size}.png`));
  }

  // Chrome & Firefox targets banayein
  for (const target of ["chrome", "firefox"]) {
    const out = resolve(DIST, target);
    await mkdir(out, { recursive: true });
    await cp(stageDir, out, { recursive: true });
    const manifestSrc = resolve(ROOT, `manifests/manifest.${target}.json`);
    const manifestJson = await readFile(manifestSrc, "utf8");
    await writeFile(resolve(out, "manifest.json"), manifestJson, "utf8");
  }

  await rm(stageDir, { recursive: true, force: true });

  // Local MCP stdio server build karein (Node target)
  await build({
    configFile: false,
    logLevel: "silent",
    resolve: {
      alias: {
        "@shared": resolve(ROOT, "src/shared"),
        "@analyzer": resolve(ROOT, "src/analyzer"),
      },
    },
    build: {
      outDir: DIST,
      emptyOutDir: false,
      sourcemap: false,
      minify: "esbuild",
      ssr: resolve(ROOT, "src/mcp/server.ts"),
      rollupOptions: {
        output: {
          entryFileNames: "mcp-server.js",
          format: "es",
        },
      },
    },
  });

  console.log("Build complete: dist/chrome, dist/firefox, and dist/mcp-server.js");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
