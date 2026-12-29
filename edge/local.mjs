import api from "./dist.mjs";
import { createServer } from "node:http";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
export function memory() {
  const db = new DatabaseSync(":memory:");
  db.exec(
    readFileSync(
      new URL("./drizzle/0000_sessions.sql", import.meta.url),
      "utf8",
    ),
  );
  db.exec(
    readFileSync(new URL("./drizzle/0001_keys.sql", import.meta.url), "utf8"),
  );
  db.exec(
    readFileSync(new URL("./drizzle/0002_oauth.sql", import.meta.url), "utf8"),
  );
  return {
    prepare(sql) {
      return {
        run: () => db.prepare(sql).run(),
        bind(...args) {
          const stmt = db.prepare(sql);
          return {
            run: () => stmt.run(...args),
            first: () => stmt.get(...args),
            all: () => ({ results: stmt.all(...args) }),
          };
        },
      };
    },
    batch(items) {
      return items.map((x) => x.run());
    },
  };
}
if (process.argv[2] === "serve") {
  const DB = memory();
  createServer(async (req, res) => {
    // Native Site identity is trusted only behind the hosting ingress.
    for (const key of Object.keys(req.headers))
      if (key.startsWith("oai-")) delete req.headers[key];
    if (process.argv.includes("--demo-user")) {
      req.headers["oai-authenticated-user-id"] = "loopback";
      req.headers["oai-authenticated-user-email"] = "local@example.invalid";
    }
    const req2 = new Request("http://127.0.0.1:8899" + req.url, {
      method: req.method,
      headers: req.headers,
      ...(req.method === "POST" ? { body: req, duplex: "half" } : {}),
    });
    const r = await api.fetch(req2, { DB });
    res.writeHead(r.status, Object.fromEntries(r.headers));
    res.end(Buffer.from(await r.arrayBuffer()));
  }).listen(8899, "127.0.0.1", () => console.log("listening"));
}
