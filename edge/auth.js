// The Sites ingress owns sign-in and strips externally supplied identity headers.
// Do not expose this Worker directly behind a proxy that passes client oai-* headers.
const keyLife = 90 * 86400;
const noStore = {
  "Cache-Control": "private, no-store",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
};
function page(path) {
  const routes = {
    "/": "index.html",
    "/app.js": "app.js",
    "/style.css": "style.css",
    "/global": "global.html",
    "/global.css": "global.css",
    "/global.mjs": "global.mjs",
    "/alignment.mjs": "alignment.mjs",
    "/industry": "industry.html",
    "/industry.mjs": "industry.mjs",
    "/auto": "auto.html",
    "/auto.mjs": "auto.mjs",
    "/hk-cars.mjs": "hk-cars.mjs",
    "/private": "private.html",
    "/private.mjs": "private.mjs",
    "/mapping.mjs": "mapping.mjs",
    "/local-data.mjs": "local-data.mjs",
  };
  if (!Object.hasOwn(routes, path)) return null;
  const file = routes[path];
  const type = file.endsWith(".html")
    ? "text/html"
    : file.endsWith(".css")
      ? "text/css"
      : "text/javascript";
  const connect = path === "/private" ? "'none'" : "'self'";
  return new Response(assets[file], {
    headers: {
      ...noStore,
      "Content-Type": type + "; charset=utf-8",
      "Content-Security-Policy":
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src " +
        connect +
        "; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      "X-Frame-Options": "DENY",
    },
  });
}
function denied(invalid) {
  return Response.json(
    { error: invalid ? "invalid_token" : "authentication_required" },
    {
      status: 401,
      headers: {
        ...noStore,
        "WWW-Authenticate":
          'Bearer realm="TickerLight"' +
          (invalid ? ', error="invalid_token"' : ""),
      },
    },
  );
}
async function authorize(req, db, path) {
  const h = req.headers;
  if (path === "/mcp") {
    const user = h.get("oai-authenticated-user-id");
    return user ? "site:" + (await digest(["site", user])) : null;
  }
  const match = /^Bearer (tl_[0-9a-f]{64})$/i.exec(
    h.get("authorization") || "",
  );
  if (!match) return null;
  const record = await db
    .prepare("SELECT id FROM access_keys WHERE fingerprint = ? AND expires > ?")
    .bind(await digest(match[1]), now())
    .first();
  return record ? "key:" + record.id : null;
}
async function manage(req, db, url) {
  const reply = (body, status = 200) =>
    Response.json(body, { status, headers: noStore });
  const h = req.headers;
  const user = h.get("oai-authenticated-user-id");
  if (!user || !h.get("oai-authenticated-user-email"))
    return reply({ signedIn: false }, 401);
  const owner = await digest(["owner", user]),
    ts = now();
  const route = url.pathname;
  if (route === "/api/keys" && req.method === "GET") {
    const { results } = await db
      .prepare(
        "SELECT id, created, expires FROM access_keys WHERE owner=? AND expires>? ORDER BY created DESC",
      )
      .bind(owner, ts)
      .all();
    return reply({ signedIn: true, keys: results });
  }
  if (
    h.get("origin") !== url.origin ||
    h.get("x-tickerlight-action") !== "keys" ||
    (h.get("sec-fetch-site") && h.get("sec-fetch-site") !== "same-origin")
  )
    return reply({ error: "same_origin_required" }, 403);
  if (req.method === "POST" && route === "/api/keys") {
    const id = crypto.randomUUID(),
      key = "tl_" + token(),
      expires = ts + keyLife;
    const sum = await digest(key);
    // Atomic issuance cap. Return the full credential only on successful creation.
    const [, insert] = await db.batch([
      db.prepare("DELETE FROM access_keys WHERE expires<=?").bind(ts),
      db
        .prepare(
          "INSERT INTO access_keys (id,owner,fingerprint,created,expires) SELECT ?,?,?,?,? WHERE (SELECT count(*) FROM access_keys WHERE owner=?) < 5",
        )
        .bind(id, owner, sum, ts, expires, owner),
    ]);
    if (!(insert.meta?.changes ?? insert.changes))
      return reply({ error: "key_limit" }, 409);
    return reply({ key, id, created: ts, expires }, 201);
  }
  const id = /^\/api\/keys\/([0-9a-f-]{36})$/.exec(route)?.[1];
  if (req.method === "DELETE" && id) {
    const removed = await db
      .prepare("DELETE FROM access_keys WHERE id=? AND owner=?")
      .bind(id, owner)
      .run();
    return (removed.meta?.changes ?? removed.changes)
      ? reply({ removed: true })
      : reply({ error: "not_found" }, 404);
  }
  return reply({ error: "not_found" }, 404);
}
