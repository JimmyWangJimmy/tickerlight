import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const dir = dirname(fileURLToPath(import.meta.url));
const read = (file) => readFileSync(join(dir, file), "utf8");
writeFileSync(
  process.argv[2] || join(dir, "dist.mjs"),
  "const assets=" +
    JSON.stringify(
      Object.fromEntries(
        ["index.html", "app.js", "style.css"].map((f) => [f, read(f)]),
      ),
    ) +
    ";\nconst tools=" +
    JSON.stringify(JSON.parse(read("catalog.json"))) +
    ";\n" +
    ["feeds", "signals", "study", "auth", "server"]
      .map((m) => read(m + ".js"))
      .join("\n"),
);
