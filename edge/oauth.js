// The Sites gateway supplies the authenticated resource owner's identity.
// Public clients use authorization code + S256. No client secrets or passwords.
const scopeRead = "research.read";
const authReply = (body, status = 200, headers = {}) =>
  Response.json(body, { status, headers: { ...noStore, ...headers } });
const oauthFail = (error = "invalid_request", status = 400) =>
  authReply({ error }, status);
const oauthURL = (base) => base + "/api/mcp";
function callbackAllowed(uri) {
  return (
    typeof uri === "string" &&
    (/^https:\/\/chatgpt\.com\/connector_platform_oauth_redirect$/.test(uri) ||
      /^https:\/\/chatgpt\.com\/connector\/oauth\/[a-zA-Z0-9_-]{1,128}$/.test(
        uri,
      ) ||
      (/^http:\/\/(localhost|127\.0\.0\.1):[1-9]\d{2,4}\/(callback|oauth\/callback)$/.test(
        uri,
      ) &&
        Number(uri.split(":")[2].split("/")[0]) <= 65535))
  );
}
async function remember(db, prefix, id, owner, payload, seconds) {
  await db
    .prepare("INSERT INTO oauth VALUES (?,?,?,?)")
    .bind(
      prefix + (await digest(id)),
      owner,
      JSON.stringify(payload),
      now() + seconds,
    )
    .run();
}
async function recall(db, prefix, id, consume = false) {
  if (!id || !/^([a-f0-9]{64})$/.test(id)) return null;
  const query = consume
    ? "DELETE FROM oauth WHERE k=? AND expires>? RETURNING payload,owner"
    : "SELECT payload,owner FROM oauth WHERE k=? AND expires>?";
  const row = await db
    .prepare(query)
    .bind(prefix + (await digest(id)), now())
    .first();
  return row ? { ...JSON.parse(row.payload), owner: row.owner } : null;
}
async function pkce(verifier) {
  const bytes = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(verifier),
  );
  return btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replaceAll("+", "-")
    .replaceAll("/", "_")
    .replace(/=+$/, "");
}
async function webUser(req) {
  const id = req.headers.get("oai-authenticated-user-id");
  return id ? await digest(["site", id]) : null;
}
async function authorize(req, db, path) {
  if (path === "/mcp") {
    const owner = await webUser(req);
    return owner ? "site:" + owner : null;
  }
  const match = /^Bearer ([0-9a-f]{64})$/i.exec(
    req.headers.get("authorization") || "",
  );
  const record = match && (await recall(db, "access:", match[1]));
  return record && record.resource === oauthURL(new URL(req.url).origin)
    ? "oauth:" + record.owner + ":" + record.client_id
    : null;
}
function denied(req) {
  const url = new URL(req.url);
  return authReply(
    {
      error: req.headers.has("authorization")
        ? "invalid_token"
        : "authentication_required",
    },
    401,
    {
      "WWW-Authenticate":
        'Bearer resource_metadata="' +
        url.origin +
        "/.well-known/oauth-protected-resource" +
        url.pathname +
        '", scope="' +
        scopeRead +
        '"',
    },
  );
}
function oauthPage(content) {
  return new Response(
    '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TickerLight · 授权</title><link rel="stylesheet" href="/style.css"><main class="wrap section">' +
      content +
      "</main></html>",
    {
      headers: {
        ...noStore,
        // Form submissions need an Origin. Never include authorization parameters in Referer.
        "Referrer-Policy": "strict-origin",
        "Content-Type": "text/html; charset=utf-8",
        "Content-Security-Policy":
          "default-src 'none'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        "X-Frame-Options": "DENY",
      },
    },
  );
}
function locationReply(to) {
  return new Response(null, {
    status: 303,
    headers: { ...noStore, Location: to },
  });
}
function uniqueParams(p) {
  const keys = [...p.keys()];
  return keys.length === new Set(keys).size;
}
let regMinute = 0,
  regCount = 0;
async function oauthRoute(req, db, url) {
  const { origin: base, pathname: path, searchParams: q } = url,
    resource = oauthURL(base);
  const owner = await webUser(req);
  if (req.method === "GET") {
    if (
      [
        "/.well-known/oauth-protected-resource/api/mcp",
        "/.well-known/oauth-protected-resource",
      ].includes(path)
    )
      return authReply({
        resource,
        authorization_servers: [base],
        scopes_supported: [scopeRead],
        bearer_methods_supported: ["header"],
      });
    if (path === "/.well-known/oauth-authorization-server")
      return authReply({
        issuer: base,
        authorization_endpoint: base + "/oauth/authorize",
        registration_endpoint: base + "/oauth/register",
        token_endpoint: base + "/oauth/token",
        revocation_endpoint: base + "/oauth/revoke",
        token_endpoint_auth_methods_supported: ["none"],
        response_types_supported: ["code"],
        grant_types_supported: ["authorization_code", "refresh_token"],
        code_challenge_methods_supported: ["S256"],
        scopes_supported: [scopeRead],
        authorization_response_iss_parameter_supported: true,
      });
    if (path === "/oauth/account") {
      if (!owner)
        return locationReply(
          "/signin-with-chatgpt?return_to=%2Foauth%2Faccount",
        );
      return oauthPage(
        '<h2>TickerLight</h2><p>已登录 · 只读数据研究</p><p><a href="/global">进入全球对比 →</a></p><form method="post" action="/oauth/disconnect"><button>撤销全部外部客户端授权</button></form>',
      );
    }
    if (path !== "/oauth/authorize") return oauthFail("not_found", 404);
    if (url.href.length > 4096 || !uniqueParams(q)) return oauthFail();
    const {
      client_id,
      redirect_uri,
      response_type,
      code_challenge,
      code_challenge_method,
      state,
      scope,
    } = Object.fromEntries(q);
    const client = await recall(db, "client:", client_id);
    if (
      !client ||
      !client.redirects.includes(redirect_uri) ||
      !callbackAllowed(redirect_uri)
    )
      return oauthFail("invalid_client");
    if (
      response_type !== "code" ||
      code_challenge_method !== "S256" ||
      !/^[A-Za-z0-9_-]{43}$/.test(code_challenge || "") ||
      !state ||
      state.length > 1024 ||
      q.get("resource") !== resource ||
      (scope && scope !== scopeRead)
    )
      return oauthFail();
    if (!owner)
      return locationReply(
        "/signin-with-chatgpt?return_to=" +
          encodeURIComponent(path + url.search),
      );
    const nonce = token();
    await remember(
      db,
      "request:",
      nonce,
      owner,
      { client_id, redirect_uri, code_challenge, state, resource },
      300,
    );
    const clientName = redirect_uri.startsWith("https:")
      ? "ChatGPT"
      : "本机客户端 " + new URL(redirect_uri).host;
    return oauthPage(
      '<div class="micro">TICKERLIGHT / OAUTH</div><h2>允许 ' +
        clientName +
        ' 查询研究数据？</h2><p>允许读取公开市场、企业经营与产业统计，生成和复核研究快照。无法查看持仓、交易或访问本机文件。可随时在账户页撤销。</p><form method="post" action="/oauth/approve"><input type="hidden" name="nonce" value="' +
        nonce +
        '"><button class="primary" name="decision" value="allow">允许只读访问</button>　<button name="decision" value="deny">取消</button></form>',
    );
  }
  if (req.method !== "POST" || url.search) return oauthFail();
  if (
    ["/oauth/approve", "/oauth/disconnect"].includes(path) &&
    (!owner || req.headers.get("origin") !== base)
  )
    return oauthFail("access_denied", 403);
  let raw;
  try {
    raw = new TextDecoder().decode(await limited(req.body, 8192));
  } catch {
    return oauthFail();
  }
  if (path === "/oauth/register") {
    if (regMinute !== Math.floor(now() / 60)) {
      regMinute = Math.floor(now() / 60);
      regCount = 0;
    }
    if (++regCount > 60) return oauthFail("slow_down", 429);
    let body;
    try {
      body = JSON.parse(raw);
    } catch {
      return oauthFail();
    }
    const r = body?.redirect_uris;
    if (
      !Array.isArray(r) ||
      !r.length ||
      r.length > 4 ||
      !r.every(callbackAllowed) ||
      (body.token_endpoint_auth_method &&
        body.token_endpoint_auth_method !== "none")
    )
      return oauthFail("invalid_client_metadata");
    const id = token();
    await db.prepare("DELETE FROM oauth WHERE expires<=?").bind(now()).run();
    await remember(db, "client:", id, "public", { redirects: r }, 365 * 86400);
    return authReply(
      {
        client_id: id,
        client_id_issued_at: now(),
        redirect_uris: r,
        token_endpoint_auth_method: "none",
        scope: scopeRead,
        grant_types: ["authorization_code", "refresh_token"],
        response_types: ["code"],
      },
      201,
    );
  }
  if (
    !req.headers
      .get("content-type")
      ?.startsWith("application/x-www-form-urlencoded")
  )
    return oauthFail();
  const p = new URLSearchParams(raw);
  if (!uniqueParams(p)) return oauthFail();
  if (path === "/oauth/disconnect") {
    await db.prepare("DELETE FROM oauth WHERE owner=?").bind(owner).run();
    return oauthPage('<h2>已撤销外部客户端授权</h2><a href="/">返回首页</a>');
  }
  if (path === "/oauth/approve") {
    const request = await recall(db, "request:", p.get("nonce"), true);
    if (!request || request.owner !== owner || request.resource !== resource)
      return oauthFail("invalid_grant");
    const redirect = new URL(request.redirect_uri);
    redirect.searchParams.set("iss", base);
    redirect.searchParams.set("state", request.state);
    if (p.get("decision") === "allow") {
      const code = token();
      await remember(db, "code:", code, owner, request, 90);
      redirect.searchParams.set("code", code);
    } else redirect.searchParams.set("error", "access_denied");
    return locationReply(redirect.href);
  }
  if (path === "/oauth/revoke") {
    const id = p.get("token");
    if (id)
      for (const prefix of ["refresh:", "access:"])
        await recall(db, prefix, id, true);
    return authReply({});
  }
  if (path !== "/oauth/token") return oauthFail("not_found", 404);
  const {
    client_id,
    grant_type,
    redirect_uri,
    code_verifier,
    code,
    refresh_token,
  } = Object.fromEntries(p);
  const renew = grant_type === "refresh_token";
  if (!renew && grant_type !== "authorization_code")
    return oauthFail("unsupported_grant_type");
  if (p.has("resource") && p.get("resource") !== resource)
    return oauthFail("invalid_target");
  if (p.has("scope") && p.get("scope") !== scopeRead)
    return oauthFail("invalid_scope");
  const prefix = renew ? "refresh:" : "code:",
    grantId = renew ? refresh_token : code;
  const grant = await recall(db, prefix, grantId);
  if (!grant || grant.client_id !== client_id || grant.resource !== resource)
    return oauthFail("invalid_grant");
  if (
    !renew &&
    (grant.redirect_uri !== redirect_uri ||
      !/^[\w.~\-]{43,128}$/.test(code_verifier || "") ||
      (await pkce(code_verifier)) !== grant.code_challenge)
  )
    return oauthFail("invalid_grant");
  if (!(await recall(db, prefix, grantId, true)))
    return oauthFail("invalid_grant");
  const access = token(),
    refresh = token();
  await remember(
    db,
    "access:",
    access,
    grant.owner,
    { resource, client_id },
    3600,
  );
  await remember(
    db,
    "refresh:",
    refresh,
    grant.owner,
    { resource, client_id },
    30 * 86400,
  );
  return authReply({
    access_token: access,
    token_type: "Bearer",
    expires_in: 3600,
    refresh_token: refresh,
    scope: scopeRead,
  });
}
