-- Birdy Cam photo list. Pictures live in the R2 bucket birdy-photos under full/<id>.jpg and thumb/<id>.jpg.
-- Nothing about the people pictured is stored beyond the caption the owner types.
CREATE TABLE IF NOT EXISTS photos (
  id TEXT PRIMARY KEY,
  caption TEXT NOT NULL DEFAULT '',
  alt TEXT NOT NULL,
  width INTEGER NOT NULL,
  height INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX IF NOT EXISTS photos_newest ON photos (created_at DESC, id DESC);
