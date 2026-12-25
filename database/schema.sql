CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS itinerary (
  day TEXT PRIMARY KEY, dest TEXT NOT NULL, stint INTEGER NOT NULL, day_in_stint INTEGER NOT NULL,
  travel_from TEXT);
CREATE TABLE IF NOT EXISTS schedule (
  day TEXT NOT NULL, pos INTEGER NOT NULL, at TEXT NOT NULL, activity TEXT NOT NULL, title TEXT NOT NULL,
  place TEXT NOT NULL, dest TEXT NOT NULL, outfit TEXT, PRIMARY KEY (day, pos));
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY, day TEXT NOT NULL, slot TEXT NOT NULL, kind TEXT NOT NULL,
  format TEXT NOT NULL, title TEXT NOT NULL, dest TEXT NOT NULL, outfit TEXT, activity TEXT,
  scheduled_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'planned',
  hook TEXT, caption TEXT, hashtags TEXT, alt_text TEXT, location_label TEXT, voiceover TEXT, shots TEXT,
  parent_id INTEGER REFERENCES posts(id), media_path TEXT, cover_path TEXT, backend TEXT,
  seed INTEGER NOT NULL DEFAULT 0, trend TEXT, product_id INTEGER, extra TEXT, writer TEXT, audio TEXT, error TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE (day, slot));
CREATE INDEX IF NOT EXISTS posts_status ON posts(status, scheduled_at);
CREATE INDEX IF NOT EXISTS posts_caption ON posts(caption);
CREATE TABLE IF NOT EXISTS assets (
  id INTEGER PRIMARY KEY, post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE, shot INTEGER, kind TEXT NOT NULL,
  path TEXT NOT NULL, sha256 TEXT NOT NULL, backend TEXT NOT NULL, seed INTEGER, prompt TEXT,
  verdict TEXT NOT NULL DEFAULT 'pending', similarity REAL, geometry REAL, report TEXT,
  human_ok INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS publications (
  id INTEGER PRIMARY KEY, post_id INTEGER NOT NULL REFERENCES posts(id), platform TEXT NOT NULL,
  media_sha256 TEXT NOT NULL, state TEXT NOT NULL, container_id TEXT, remote_id TEXT, permalink TEXT,
  attempts INTEGER NOT NULL DEFAULT 0, next_try_at TEXT, error TEXT, published_at TEXT,
  UNIQUE (post_id, platform), UNIQUE (platform, media_sha256));
CREATE TABLE IF NOT EXISTS feed_items (
  id INTEGER PRIMARY KEY, feed TEXT NOT NULL, title TEXT NOT NULL, link TEXT NOT NULL UNIQUE,
  published TEXT, topics TEXT, score REAL NOT NULL DEFAULT 0, fetched_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS products (
  id INTEGER PRIMARY KEY, brand TEXT NOT NULL, name TEXT NOT NULL, category TEXT, url TEXT NOT NULL UNIQUE,
  price REAL, currency TEXT, availability TEXT, verified_at TEXT NOT NULL, source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS analytics (
  post_id INTEGER NOT NULL REFERENCES posts(id), platform TEXT NOT NULL, day TEXT NOT NULL, metric TEXT NOT NULL,
  value REAL NOT NULL, PRIMARY KEY (post_id, platform, day, metric));
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL DEFAULT (datetime('now')), level TEXT NOT NULL, area TEXT NOT NULL, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS calls (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL DEFAULT (datetime('now')), host TEXT NOT NULL, method TEXT NOT NULL,
  allowed INTEGER NOT NULL, cost_inr REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS withdrawn (
  container_id TEXT PRIMARY KEY, post_id INTEGER NOT NULL, at TEXT NOT NULL DEFAULT (datetime('now')));
