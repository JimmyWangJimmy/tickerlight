import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
const read = (key) =>
  JSON.parse(readFileSync(join(process.argv[2], key + ".json")));
const index = read("index"),
  seed = {},
  markets = new Set();
if (read("status").length) throw Error("Release has retained sources");
for (const key of Object.keys(index.catalog)) {
  if (!/^[a-z0-9_]+$/.test(key)) throw Error("Invalid series name");
  const data = read(key);
  if (key !== data.metric || !data.periods.length) throw Error(key);
  seed[key] = data;
  if (!data.labels) for (const c of Object.keys(data.rows)) markets.add(c);
}
index.markets = [...markets].sort();
index.checked = Object.values(seed)
  .map((d) => d.checked)
  .sort()[0];
writeFileSync(
  new URL("world-index.json", import.meta.url),
  JSON.stringify(index, null, 2) + "\n",
);
writeFileSync(
  new URL("world-seed.json", import.meta.url),
  "{\n" +
    Object.entries(seed)
      .map(([k, d]) => JSON.stringify(k) + ":" + JSON.stringify(d))
      .join(",\n") +
    "\n}\n",
);
