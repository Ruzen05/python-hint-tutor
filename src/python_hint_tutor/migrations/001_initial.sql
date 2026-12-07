CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exercises (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    title TEXT NOT NULL,
    difficulty TEXT NOT NULL,
    prompt TEXT NOT NULL,
    starter_code TEXT NOT NULL,
    concept_notes TEXT NOT NULL,
    tests_code TEXT NOT NULL,
    function_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempt_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    code_submitted TEXT NOT NULL,
    passed INTEGER NOT NULL,
    error_type TEXT,
    hint_level INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (exercise_id) REFERENCES exercises(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS topic_stats (
    topic TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL DEFAULT 0,
    failures INTEGER NOT NULL DEFAULT 0,
    hints_used INTEGER NOT NULL DEFAULT 0,
    solved INTEGER NOT NULL DEFAULT 0,
    struggle_score REAL NOT NULL DEFAULT 0.0,
    last_practiced_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_attempt_logs_exercise_id ON attempt_logs(exercise_id);
CREATE INDEX IF NOT EXISTS idx_attempt_logs_topic ON attempt_logs(topic);
CREATE INDEX IF NOT EXISTS idx_attempt_logs_created_at ON attempt_logs(created_at);
