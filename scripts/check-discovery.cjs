const { readdirSync } = require("node:fs");
const { join } = require("node:path");
const { execFileSync } = require("node:child_process");
const expected = readdirSync("tests", { recursive: true }).filter((f) => f.endsWith(".test.ts")).map((f) => join("tests", f).replaceAll("\\", "/"));
const output = execFileSync(process.execPath, ["node_modules/vitest/vitest.mjs", "list", "--filesOnly"], { encoding: "utf8" }).replaceAll("\\", "/");
for (const path of expected) if (!output.includes(path)) throw new Error("Undiscovered test: " + path);
if (!expected.length) throw new Error("No tests");
console.log("Discovered unit/architecture suites:", expected.length);
