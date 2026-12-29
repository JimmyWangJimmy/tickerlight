// The Sites ingress owns sign-in and strips externally supplied identity headers.
// Do not expose this Worker directly behind a proxy that passes client oai-* headers.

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
    "/privacy": "privacy.html",
    "/terms": "terms.html",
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
