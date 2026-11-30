CREATE TABLE IF NOT EXISTS cron_events (
  id TEXT PRIMARY KEY,
  scheduled_at TEXT,
  started_at TEXT NOT NULL,
  finished_at TEXT NOT NULL,
  state TEXT NOT NULL,
  role TEXT,
  ai_called INTEGER NOT NULL CHECK(ai_called IN (0,1)),
  sanitized_error TEXT
) STRICT;
CREATE INDEX IF NOT EXISTS cron_events_latest ON cron_events(finished_at DESC,id DESC);
CREATE TRIGGER IF NOT EXISTS cron_events_no_replace BEFORE INSERT ON cron_events WHEN EXISTS(SELECT 1 FROM cron_events WHERE id=NEW.id) BEGIN SELECT RAISE(ABORT,'Immutable cron receipt'); END;
CREATE TRIGGER IF NOT EXISTS cron_events_no_update BEFORE UPDATE ON cron_events BEGIN SELECT RAISE(ABORT,'Immutable cron receipt'); END;
CREATE TRIGGER IF NOT EXISTS cron_events_no_delete BEFORE DELETE ON cron_events BEGIN SELECT RAISE(ABORT,'Immutable cron receipt'); END;
