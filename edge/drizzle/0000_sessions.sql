CREATE TABLE cache (k TEXT PRIMARY KEY, payload TEXT NOT NULL, expires INTEGER NOT NULL);
--> statement-breakpoint
CREATE INDEX by_expiry ON cache(expires);
