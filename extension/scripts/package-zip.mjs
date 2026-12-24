import { execFileSync } from "child_process";
import { existsSync, rmSync, statSync } from "fs";
import { dirname, resolve } from "path";
import { fileURLToPath } from "url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const rootDir = resolve(__dirname, "..");
const distDir = resolve(rootDir, "dist");
const zipPath = resolve(rootDir, "dataloom-extension.zip");

if (!existsSync(distDir)) {
  console.error("Error: extension/dist does not exist. Run `npm run build` first.");
  process.exit(1);
}

if (existsSync(zipPath)) {
  rmSync(zipPath, { force: true });
}

if (process.platform === "win32") {
  const psCommand = [
    "$ProgressPreference = 'SilentlyContinue'",
    "Add-Type -AssemblyName System.IO.Compression.FileSystem",
    `[System.IO.Compression.ZipFile]::CreateFromDirectory('${distDir.replace(/'/g, "''")}', '${zipPath.replace(/'/g, "''")}')`,
  ].join("; ");

  execFileSync("powershell", ["-NoProfile", "-Command", psCommand], {
    stdio: "inherit",
  });
} else {
  execFileSync("zip", ["-r", zipPath, "."], { cwd: distDir, stdio: "inherit" });
}

const sizeKb = (statSync(zipPath).size / 1024).toFixed(1);
console.log(
  `Packaged ${zipPath} (${sizeKb} KB) — ready for GitHub Releases or Chrome Web Store.`
);
