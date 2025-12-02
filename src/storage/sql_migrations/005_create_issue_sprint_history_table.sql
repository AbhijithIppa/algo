-- Create issue_sprint_history table
-- Many-to-many relationship between issues and sprints with temporal tracking

CREATE TABLE IF NOT EXISTS issue_sprint_history (
    id SERIAL PRIMARY KEY,
    issue_id VARCHAR(50) NOT NULL,
    sprint_id INTEGER NOT NULL,
    entered_at TIMESTAMP NOT NULL,
    left_at TIMESTAMP,
    created_in_db TIMESTAMP DEFAULT NOW()
);

-- Add foreign key constraints
ALTER TABLE issue_sprint_history 
    DROP CONSTRAINT IF EXISTS fk_issue_sprint_history_issue_id;

ALTER TABLE issue_sprint_history 
    ADD CONSTRAINT fk_issue_sprint_history_issue_id 
    FOREIGN KEY (issue_id) 
    REFERENCES issues(issue_id) 
    ON DELETE CASCADE;

ALTER TABLE issue_sprint_history 
    DROP CONSTRAINT IF EXISTS fk_issue_sprint_history_sprint_id;

ALTER TABLE issue_sprint_history 
    ADD CONSTRAINT fk_issue_sprint_history_sprint_id 
    FOREIGN KEY (sprint_id) 
    REFERENCES sprints(sprint_id) 
    ON DELETE CASCADE;

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_issue_sprint_history_issue_id 
    ON issue_sprint_history(issue_id);

CREATE INDEX IF NOT EXISTS idx_issue_sprint_history_sprint_id 
    ON issue_sprint_history(sprint_id);

CREATE INDEX IF NOT EXISTS idx_issue_sprint_history_entered 
    ON issue_sprint_history(entered_at);

CREATE INDEX IF NOT EXISTS idx_issue_sprint_history_left 
    ON issue_sprint_history(left_at);

-- Create composite index for common queries
CREATE INDEX IF NOT EXISTS idx_issue_sprint_history_issue_sprint 
    ON issue_sprint_history(issue_id, sprint_id);

-- Create unique constraint to prevent duplicate entries
CREATE UNIQUE INDEX IF NOT EXISTS idx_issue_sprint_history_unique 
    ON issue_sprint_history(issue_id, sprint_id, entered_at);

COMMENT ON TABLE issue_sprint_history IS 'Many-to-many relationship tracking issues in sprints over time';
COMMENT ON COLUMN issue_sprint_history.entered_at IS 'Timestamp when issue was added to sprint';
COMMENT ON COLUMN issue_sprint_history.left_at IS 'Timestamp when issue was removed from sprint (NULL if still in sprint)';
