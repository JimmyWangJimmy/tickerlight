import { gzipSync } from "node:zlib";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const dir = dirname(fileURLToPath(import.meta.url));
const read = (file) => readFileSync(join(dir, file), "utf8");
writeFileSync(
  process.argv[2] || join(dir, "dist.mjs"),
  "const carTable=" +
    JSON.stringify(JSON.parse(read("hk-cars.json"))) +
    ";\n" +
    read("cars.js") +
    "\nconst assets=" +
    JSON.stringify(
      Object.fromEntries(
        [
          "index.html",
          "app.js",
          "style.css",
          "privacy.html",
          "terms.html",
          "global.html",
          "global.css",
          "global.mjs",
          "alignment.mjs",
          "industry.html",
          "industry.mjs",
          "auto.html",
          "auto.mjs",
          "private.html",
          "private.mjs",
          "local-data.mjs",
        ].map((f) => [f, read(f)]),
      ),
    ) +
    ";\nassets['hk-cars.mjs']='export const carTable='+JSON.stringify(carTable)+';\\n'+" +
    JSON.stringify(read("cars.js") + "\nexport {carInput,carReport};") +
    ";\nconst definitions=" +
    JSON.stringify(JSON.parse(read("crosswalk.json"))) +
    ";\nassets['mapping.mjs']='export default '+JSON.stringify(definitions)+';';\nconst tools=" +
    JSON.stringify(JSON.parse(read("catalog.json"))) +
    ";\n" +
    "const initialIndustry=" +
    JSON.stringify(JSON.parse(read("industry.json"))) +
    ";\n" +
    "const worldIndex=" +
    read("world-index.json") +
    ";\nconst worldArchive=" +
    JSON.stringify(
      Object.fromEntries(
        Object.entries(JSON.parse(read("world-seed.json"))).map(([k, v]) => [
          k,
          gzipSync(JSON.stringify(v)).toString("base64"),
        ]),
      ),
    ) +
    ";\n" +
    read("alignment.mjs").replaceAll("export function", "function") +
    "\n" +
    [
      "feeds",
      "world",
      "industry",
      "signals",
      "study",
      "auth",
      "oauth",
      "server",
    ]
      .map((m) => read(m + ".js"))
      .join("\n"),
);
