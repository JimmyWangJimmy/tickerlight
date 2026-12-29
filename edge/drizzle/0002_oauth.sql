CREATE TABLE oauth (
 k TEXT PRIMARY KEY,
 owner TEXT NOT NULL,
 payload TEXT NOT NULL,
 expires INTEGER NOT NULL
);
--> statement-breakpoint
CREATE INDEX oauth_expiry ON oauth(expires);
--> statement-breakpoint
CREATE INDEX oauth_owner ON oauth(owner);
