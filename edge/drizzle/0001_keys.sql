CREATE TABLE access_keys (
 id TEXT PRIMARY KEY,
 owner TEXT NOT NULL,
 fingerprint TEXT NOT NULL UNIQUE,
 created INTEGER NOT NULL,
 expires INTEGER NOT NULL
);
--> statement-breakpoint
CREATE INDEX keys_by_owner ON access_keys(owner,expires);
--> statement-breakpoint
CREATE INDEX keys_by_expiry ON access_keys(expires);
