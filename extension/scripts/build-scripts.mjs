import * as esbuild from "esbuild";
import { resolve, dirname } from "path";
import { fileURLToPath } from "url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const rootDir = resolve(__dirname, "..");

const apiBaseUrl = (process.env.VITE_API_BASE_URL || "").trim().replace(/\/+$/, "");

async function buildExtensionScripts() {
  // 1. Background Service Worker (MV3 supports ES module)
  await esbuild.build({
    entryPoints: [resolve(rootDir, "src/background/service_worker.ts")],
    bundle: true,
    format: "esm",
    target: "chrome120",
    outfile: resolve(rootDir, "dist/background.js"),
    sourcemap: false,
    define: {
      "import.meta.env.VITE_API_BASE_URL": JSON.stringify(apiBaseUrl),
    },
  });

  // 2. Content Script (self-contained IIFE so chrome.scripting.executeScript works reliably)
  await esbuild.build({
    entryPoints: [resolve(rootDir, "src/content/content_script.ts")],
    bundle: true,
    format: "iife",
    target: "chrome120",
    outfile: resolve(rootDir, "dist/content.js"),
    sourcemap: false,
  });

  console.log(
    `Built dist/background.js and dist/content.js cleanly (API default: ${
      apiBaseUrl || "http://127.0.0.1:8000"
    }).`
  );
}

buildExtensionScripts().catch((err) => {
  console.error(err);
  process.exit(1);
});
