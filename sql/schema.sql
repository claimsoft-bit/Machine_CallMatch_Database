PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quo_call_id TEXT NOT NULL UNIQUE,
    direction TEXT,
    status TEXT,
    started_at TEXT,
    completed_at TEXT,
    duration_seconds INTEGER,
    phone_number_id TEXT,
    participant_phone TEXT,
    contact_ids TEXT,
    recording_url TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS call_transcripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id INTEGER NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
    quo_call_id TEXT NOT NULL,
    raw_dialogue_json TEXT,
    plain_text TEXT NOT NULL,
    language TEXT,
    duration_seconds INTEGER,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS call_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id INTEGER NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
    quo_call_id TEXT NOT NULL,
    summary_json TEXT,
    next_steps_json TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS fitment_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id INTEGER REFERENCES calls(id) ON DELETE SET NULL,
    customer_question TEXT,
    machine_make TEXT,
    machine_model TEXT,
    machine_year INTEGER,
    machine_type TEXT,
    serial_number TEXT,
    attachment_or_part TEXT,
    product_sku TEXT,
    fitment_status TEXT NOT NULL CHECK (
        fitment_status IN ('fits', 'does_not_fit', 'conditional', 'unknown', 'needs_more_info')
    ),
    fitment_answer TEXT NOT NULL,
    constraints_json TEXT NOT NULL DEFAULT '[]',
    required_specs_json TEXT NOT NULL DEFAULT '{}',
    confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
    evidence_quote TEXT,
    needs_human_review INTEGER NOT NULL DEFAULT 1,
    review_status TEXT NOT NULL DEFAULT 'pending' CHECK (
        review_status IN ('pending', 'approved', 'corrected', 'rejected', 'needs_more_info')
    ),
    reviewed_by TEXT,
    reviewed_at TEXT,
    review_notes TEXT,
    crm_external_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS machine_specs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    make TEXT NOT NULL,
    model TEXT NOT NULL,
    year_start INTEGER,
    year_end INTEGER,
    machine_type TEXT,
    hydraulic_flow_gpm REAL,
    hydraulic_pressure_psi INTEGER,
    operating_capacity_lbs INTEGER,
    horsepower REAL,
    coupler_type TEXT,
    notes TEXT,
    source TEXT,
    confidence REAL NOT NULL DEFAULT 0.5 CHECK (confidence >= 0 AND confidence <= 1),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(make, model, year_start, year_end)
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT UNIQUE,
    name TEXT NOT NULL,
    category TEXT,
    required_flow_min_gpm REAL,
    required_flow_max_gpm REAL,
    required_pressure_psi INTEGER,
    compatible_couplers TEXT,
    machine_class TEXT,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS fitment_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_name TEXT NOT NULL,
    machine_make TEXT,
    machine_model TEXT,
    product_sku TEXT,
    rule_type TEXT NOT NULL,
    condition_json TEXT NOT NULL DEFAULT '{}',
    answer TEXT NOT NULL,
    source_case_id INTEGER REFERENCES fitment_cases(id) ON DELETE SET NULL,
    source_call_id INTEGER REFERENCES calls(id) ON DELETE SET NULL,
    confidence REAL NOT NULL DEFAULT 0.5 CHECK (confidence >= 0 AND confidence <= 1),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    event_type TEXT NOT NULL,
    external_id TEXT,
    payload_json TEXT NOT NULL,
    processed_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_fitment_cases_machine ON fitment_cases(machine_make, machine_model);
CREATE INDEX IF NOT EXISTS idx_fitment_cases_product ON fitment_cases(product_sku, attachment_or_part);
CREATE INDEX IF NOT EXISTS idx_fitment_cases_review ON fitment_cases(needs_human_review, created_at);
CREATE INDEX IF NOT EXISTS idx_fitment_cases_review_status ON fitment_cases(review_status, created_at);
CREATE INDEX IF NOT EXISTS idx_machine_specs_lookup ON machine_specs(make, model);
CREATE INDEX IF NOT EXISTS idx_products_sku ON products(sku);
CREATE UNIQUE INDEX IF NOT EXISTS idx_call_transcripts_quo_call_id ON call_transcripts(quo_call_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_call_summaries_quo_call_id ON call_summaries(quo_call_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_raw_events_dedupe ON raw_events(source, event_type, external_id)
WHERE external_id IS NOT NULL;
