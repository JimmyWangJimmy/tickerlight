import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const dir = dirname(fileURLToPath(import.meta.url));
const read = (file) => readFileSync(join(dir, file), "utf8");
writeFileSync(
  process.argv[2] || join(dir, "dist.mjs"),
  "const tools=" +
    JSON.stringify(JSON.parse(read("catalog.json"))) +
    ";\n" +
    ["feeds", "study", "server"].map((m) => read(m + ".js")).join("\n"),
);
