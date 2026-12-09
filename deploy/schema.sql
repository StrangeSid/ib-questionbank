-- Per-user progress sync store, per docs/HOSTING.md ("Identity + progress sync").
-- Apply remotely with:
--   npx wrangler d1 execute ibqb-progress --remote --file=./schema.sql
-- (run from deploy/; use --local first to smoke-test against the local D1.)

CREATE TABLE IF NOT EXISTS user_progress (
  user_key TEXT NOT NULL,      -- verified Access JWT email, lower-cased. NEVER a client-sent id.
  section TEXT NOT NULL,       -- 'answers' | 'bookmarks' | 'notes' | 'prefs'
  value TEXT NOT NULL,         -- JSON string for that section (server treats it as opaque)
  updated_at INTEGER NOT NULL, -- epoch ms; last-write-wins per section
  PRIMARY KEY (user_key, section)
);
