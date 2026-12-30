-- Openbrain Schema
-- Persistent storage for SeikoClaw memory and state

-- Tiered Memories
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    content TEXT NOT NULL,
    tier TEXT CHECK(tier IN ('Core', 'Longterm', 'Midterm', 'Shortterm', 'Archived')) DEFAULT 'Shortterm',
    source TEXT,
    tags TEXT,
    weight REAL DEFAULT 1.0,
    compressed_into TEXT,
    archived_at TIMESTAMP,
    last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Learned Skills
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    description TEXT,
    example_usage TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Project Snapshots
CREATE TABLE IF NOT EXISTS project_states (
    project_name TEXT PRIMARY KEY,
    current_branch TEXT,
    last_blocker TEXT,
    next_step TEXT,
    checkpoint_data JSON,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Secrets Vault (Encrypted)
CREATE TABLE IF NOT EXISTS secrets_vault (
    secret_key TEXT PRIMARY KEY,
    encrypted_value TEXT NOT NULL,
    salt TEXT NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Usage Statistics
CREATE TABLE IF NOT EXISTS usage_stats (
    stat_date DATE DEFAULT (DATE('now')),
    provider TEXT NOT NULL, -- 'anthropic', 'google', 'local', etc.
    tokens_used INTEGER DEFAULT 0,
    requests_count INTEGER DEFAULT 0,
    PRIMARY KEY (stat_date, provider)
);

-- Generated Assets (for ArtistAgent)
CREATE TABLE IF NOT EXISTS generated_assets (
    id TEXT PRIMARY KEY,
    prompt TEXT,
    style_markers TEXT,
    bias_weight REAL,
    seed INTEGER,
    output_path TEXT,
    rating INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Conversation History Sync Watermarks
CREATE TABLE IF NOT EXISTS history_sync_state (
    conversation_id TEXT PRIMARY KEY,
    project_name TEXT,
    last_synced_step INTEGER DEFAULT 0,
    last_synced_time TIMESTAMP,
    memories_count INTEGER DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Decision Trails (from /show-me-your-work)
CREATE TABLE IF NOT EXISTS decision_trails (
    id TEXT PRIMARY KEY,
    task_id TEXT,
    decision_summary TEXT NOT NULL,
    alternatives_considered TEXT,
    rationale TEXT NOT NULL,
    tradeoffs TEXT,
    tags TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- PR & Job Outcome Analytics (Gumloop 4-bucket merge taxonomy + no-code closures)
CREATE TABLE IF NOT EXISTS job_outcomes (
    id TEXT PRIMARY KEY,
    task_id TEXT,
    line_name TEXT DEFAULT 'ad-hoc',
    playbook TEXT DEFAULT NULL,
    worker_backend TEXT DEFAULT 'agy',
    pr_url TEXT DEFAULT NULL,
    outcome TEXT CHECK(outcome IN (
        'merged_clean',
        'merged_auto_fixed',
        'merged_human_edited',
        'merged_human_authored',
        'closed_no_change',
        'closed_duplicate',
        'closed_not_repro',
        'closed_already_fixed'
    )) NOT NULL,
    human_escalations INTEGER DEFAULT 0,
    auto_fix_passes INTEGER DEFAULT 0,
    tokens_used INTEGER DEFAULT 0,
    notes TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_job_outcomes_line ON job_outcomes(line_name);
CREATE INDEX IF NOT EXISTS idx_job_outcomes_playbook ON job_outcomes(playbook);
CREATE INDEX IF NOT EXISTS idx_job_outcomes_outcome ON job_outcomes(outcome);

-- Cross-run Problem Fingerprints for Deduplication
CREATE TABLE IF NOT EXISTS problem_fingerprints (
    fingerprint TEXT PRIMARY KEY,
    line_name TEXT NOT NULL,
    subject_key TEXT NOT NULL,
    symptom_signature TEXT NOT NULL,
    status TEXT CHECK(status IN (
        'open',
        'in_progress',
        'resolved',
        'wontfix',
        'duplicate',
        'not_reproducible',
        'already_fixed'
    )) DEFAULT 'open',
    task_id TEXT DEFAULT NULL,
    pr_url TEXT DEFAULT NULL,
    cooldown_until TIMESTAMP DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_fingerprints_line_status ON problem_fingerprints(line_name, status);

-- Scoped Standing Owner Preferences (populated from human gate escalations)
CREATE TABLE IF NOT EXISTS line_preferences (
    id TEXT PRIMARY KEY,
    scope TEXT NOT NULL,
    pref_key TEXT NOT NULL,
    rule_text TEXT NOT NULL,
    rationale TEXT DEFAULT '',
    source_task_id TEXT DEFAULT NULL,
    decided_by TEXT DEFAULT 'owner',
    active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(scope, pref_key)
);
CREATE INDEX IF NOT EXISTS idx_line_preferences_scope ON line_preferences(scope, active);


