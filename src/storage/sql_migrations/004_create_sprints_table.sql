-- Create sprints table
-- Stores JIRA sprint information

CREATE TABLE IF NOT EXISTS sprints (
    sprint_id INTEGER PRIMARY KEY,
    name VARCHAR(255),
    start_date TIMESTAMP,
    end_date TIMESTAMP,
    state VARCHAR(50),
    goal TEXT,
    created_in_db TIMESTAMP DEFAULT NOW()
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_sprints_name ON sprints(name);
CREATE INDEX IF NOT EXISTS idx_sprints_start_date ON sprints(start_date);
CREATE INDEX IF NOT EXISTS idx_sprints_end_date ON sprints(end_date);
CREATE INDEX IF NOT EXISTS idx_sprints_state ON sprints(state);

-- Create index for date range queries
CREATE INDEX IF NOT EXISTS idx_sprints_date_range 
    ON sprints(start_date, end_date);

COMMENT ON TABLE sprints IS 'JIRA sprint information';
COMMENT ON COLUMN sprints.sprint_id IS 'JIRA sprint ID';
COMMENT ON COLUMN sprints.state IS 'Sprint state (active, closed, future)';
COMMENT ON COLUMN sprints.goal IS 'Sprint goal description';
