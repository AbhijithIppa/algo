-- Create changelogs table
-- Stores JIRA issue changelog history for status, assignee, and other field changes

CREATE TABLE IF NOT EXISTS changelogs (
    id SERIAL PRIMARY KEY,
    issue_id VARCHAR(50) NOT NULL,
    at TIMESTAMP NOT NULL,
    field VARCHAR(100) NOT NULL,
    from_val TEXT,
    to_val TEXT,
    by_user_id VARCHAR(50),
    by_user_name VARCHAR(255),
    created_in_db TIMESTAMP DEFAULT NOW()
);

-- Add foreign key constraint to issues table
ALTER TABLE changelogs 
    DROP CONSTRAINT IF EXISTS fk_changelogs_issue_id;

ALTER TABLE changelogs 
    ADD CONSTRAINT fk_changelogs_issue_id 
    FOREIGN KEY (issue_id) 
    REFERENCES issues(issue_id) 
    ON DELETE CASCADE;

-- Create unique constraint to prevent duplicate changelog entries
-- This ensures idempotent data ingestion
CREATE UNIQUE INDEX IF NOT EXISTS idx_changelogs_unique 
    ON changelogs(issue_id, at, field, COALESCE(from_val, ''), COALESCE(to_val, ''));

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_changelogs_issue_id ON changelogs(issue_id);
CREATE INDEX IF NOT EXISTS idx_changelogs_at ON changelogs(at);
CREATE INDEX IF NOT EXISTS idx_changelogs_field ON changelogs(field);
CREATE INDEX IF NOT EXISTS idx_changelogs_by_user ON changelogs(by_user_id);

-- Create composite index for common queries (issue + field + time)
CREATE INDEX IF NOT EXISTS idx_changelogs_issue_field_at 
    ON changelogs(issue_id, field, at);

COMMENT ON TABLE changelogs IS 'JIRA issue changelog history for field changes';
COMMENT ON COLUMN changelogs.at IS 'Timestamp when the change occurred';
COMMENT ON COLUMN changelogs.field IS 'Field that was changed (e.g., status, assignee, labels)';
COMMENT ON COLUMN changelogs.from_val IS 'Previous value of the field';
COMMENT ON COLUMN changelogs.to_val IS 'New value of the field';
