-- Create issues table
-- Stores normalized JIRA issue data with core fields and raw JSON

CREATE TABLE IF NOT EXISTS issues (
    issue_id VARCHAR(50) PRIMARY KEY,
    project VARCHAR(20) NOT NULL,
    type VARCHAR(50),
    summary TEXT,
    description TEXT,
    status VARCHAR(50),
    created_at TIMESTAMP NOT NULL,
    updated_at TIMESTAMP NOT NULL,
    reporter_id VARCHAR(50),
    reporter_name VARCHAR(255),
    assignee_id VARCHAR(50),
    assignee_name VARCHAR(255),
    priority VARCHAR(50),
    resolution VARCHAR(50),
    labels TEXT[],
    components TEXT[],
    raw_json JSONB,
    created_in_db TIMESTAMP DEFAULT NOW()
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_issues_project ON issues(project);
CREATE INDEX IF NOT EXISTS idx_issues_status ON issues(status);
CREATE INDEX IF NOT EXISTS idx_issues_assignee ON issues(assignee_id);
CREATE INDEX IF NOT EXISTS idx_issues_updated ON issues(updated_at);
CREATE INDEX IF NOT EXISTS idx_issues_created ON issues(created_at);
CREATE INDEX IF NOT EXISTS idx_issues_resolution ON issues(resolution);
CREATE INDEX IF NOT EXISTS idx_issues_reporter ON issues(reporter_id);

-- Create GIN index for JSONB raw_json field for efficient querying
CREATE INDEX IF NOT EXISTS idx_issues_raw_json ON issues USING GIN(raw_json);

-- Create GIN index for array fields
CREATE INDEX IF NOT EXISTS idx_issues_labels ON issues USING GIN(labels);
CREATE INDEX IF NOT EXISTS idx_issues_components ON issues USING GIN(components);

COMMENT ON TABLE issues IS 'Normalized JIRA issue data with core fields and raw JSON';
COMMENT ON COLUMN issues.issue_id IS 'JIRA issue key (e.g., PROJ-123)';
COMMENT ON COLUMN issues.raw_json IS 'Original JIRA API response for audit and reprocessing';
COMMENT ON COLUMN issues.labels IS 'PostgreSQL array of issue labels';
COMMENT ON COLUMN issues.components IS 'PostgreSQL array of issue components';
