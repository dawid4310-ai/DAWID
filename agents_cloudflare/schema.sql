PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS tasks (
  digest TEXT PRIMARY KEY,
  task_id TEXT NOT NULL,
  task_json TEXT NOT NULL CHECK(json_valid(task_json)),
  origin TEXT NOT NULL CHECK(origin IN ('trusted_bundle','metadata_triage_v1')),
  created_at TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS budget_days (
  day_utc TEXT PRIMARY KEY,
  task_digest TEXT NOT NULL REFERENCES tasks(digest),
  reserved_count INTEGER NOT NULL DEFAULT 0 CHECK(reserved_count BETWEEN 0 AND 8)
) STRICT;
CREATE TABLE IF NOT EXISTS jobs (
  task_digest TEXT NOT NULL REFERENCES tasks(digest),
  role TEXT NOT NULL,
  ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 0 AND 7),
  reservation_id TEXT NOT NULL UNIQUE,
  day_utc TEXT NOT NULL REFERENCES budget_days(day_utc),
  reserved_at TEXT NOT NULL,
  model_id TEXT NOT NULL,
  protocol_digest TEXT NOT NULL,
  prompt_json TEXT NOT NULL CHECK(json_valid(prompt_json)),
  request_json TEXT NOT NULL CHECK(json_valid(request_json)),
  PRIMARY KEY(task_digest, role),
  UNIQUE(task_digest,ordinal)
) STRICT;
CREATE TABLE IF NOT EXISTS outcomes (
  reservation_id TEXT PRIMARY KEY REFERENCES jobs(reservation_id),
  finished_at TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK(outcome IN ('valid_draft','error','interrupted_awaiting_review')),
  raw_json TEXT CHECK(raw_json IS NULL OR json_valid(raw_json)),
  output_json TEXT CHECK(output_json IS NULL OR json_valid(output_json)),
  error_json TEXT CHECK(error_json IS NULL OR json_valid(error_json))
) STRICT;
CREATE TABLE IF NOT EXISTS task_blocks (
  task_digest TEXT PRIMARY KEY REFERENCES tasks(digest),
  created_at TEXT NOT NULL,
  error_json TEXT NOT NULL CHECK(json_valid(error_json))
) STRICT;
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
CREATE TRIGGER IF NOT EXISTS tasks_no_update BEFORE UPDATE ON tasks BEGIN SELECT RAISE(ABORT,'Immutable task'); END;
CREATE TRIGGER IF NOT EXISTS tasks_no_delete BEFORE DELETE ON tasks BEGIN SELECT RAISE(ABORT,'Immutable task'); END;
CREATE TRIGGER IF NOT EXISTS jobs_no_update BEFORE UPDATE ON jobs BEGIN SELECT RAISE(ABORT,'Immutable reservation'); END;
CREATE TRIGGER IF NOT EXISTS jobs_no_delete BEFORE DELETE ON jobs BEGIN SELECT RAISE(ABORT,'Immutable reservation'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_update BEFORE UPDATE ON outcomes BEGIN SELECT RAISE(ABORT,'Immutable raw and outcome'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_delete BEFORE DELETE ON outcomes BEGIN SELECT RAISE(ABORT,'Immutable raw and outcome'); END;
CREATE TRIGGER IF NOT EXISTS blocks_no_update BEFORE UPDATE ON task_blocks BEGIN SELECT RAISE(ABORT,'Immutable block'); END;
CREATE TRIGGER IF NOT EXISTS blocks_no_delete BEFORE DELETE ON task_blocks BEGIN SELECT RAISE(ABORT,'Immutable block'); END;
