// Copyright (c) 2026 Wayne Davies
// SPDX-License-Identifier: GPL-3.0-or-later (see LICENSE at the repository root)

// Fails when Tauri's npm packages and Rust crates are on different minor versions: `tauri build` refuses to
// run then, and no other check notices. Both sides go up together, in one commit.
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const NPM = "package-lock.json";
const RUST = ["src-tauri/Cargo.lock"];

const read = (path) => readFileSync(fileURLToPath(new URL(`../${path}`, import.meta.url)), "utf8");
const minor = (version) => version.split(".").slice(0, 2).join(".");

const npm = Object.entries(JSON.parse(read(NPM)).packages).flatMap(([path, { version }]) => {
  const name = path.match(/^node_modules\/@tauri-apps\/(api|plugin-.+)$/)?.[1];
  return name
    ? [{ name: `@tauri-apps/${name}`, crate: name === "api" ? "tauri" : `tauri-${name}`, version }]
    : [];
});

let compared = 0;
let wrong = 0;
for (const lock of RUST) {
  const crates = new Map(
    [...read(lock).matchAll(/^name = "(.+)"\r?\nversion = "(.+)"/gm)].map(([, name, version]) => [
      name,
      version,
    ]),
  );
  for (const { name, crate, version } of npm) {
    const rust = crates.get(crate);
    if (!rust) continue;
    compared++;
    if (minor(rust) === minor(version)) continue;
    wrong++;
    console.error(`${name} is ${version}, but ${crate} is ${rust} in ${lock}`);
  }
}
if (!compared) {
  console.error("No Tauri packages found to compare");
  wrong++;
}
process.exit(wrong ? 1 : 0);
