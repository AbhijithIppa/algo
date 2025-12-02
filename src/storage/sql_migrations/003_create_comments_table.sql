-- Create comments table
-- Stores JIRA issue comments with author and timestamp information

CREATE TABLE IF NOT EXISTS comments (
    id VARCHAR(50) PRIMARY KEY,
    issue_id VARCHAR(50) NOT NULL,
    author_id VARCHAR(50),
    author_name VARCHAR(255),
    created_at TIMESTAMP NOT NULL,
    body TEXT,
    created_in_db TIMESTAMP DEFAULT NOW()
);

-- Add foreign key constraint to issues table
ALTER TABLE comments 
    DROP CONSTRAINT IF EXISTS fk_comments_issue_id;

ALTER TABLE comments 
    ADD CONSTRAINT fk_comments_issue_id 
    FOREIGN KEY (issue_id) 
    REFERENCES issues(issue_id) 
    ON DELETE CASCADE;

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_comments_issue_id ON comments(issue_id);
CREATE INDEX IF NOT EXISTS idx_comments_created ON comments(created_at);
CREATE INDEX IF NOT EXISTS idx_comments_author ON comments(author_id);

-- Create composite index for common queries (issue + created)
CREATE INDEX IF NOT EXISTS idx_comments_issue_created 
    ON comments(issue_id, created_at DESC);

COMMENT ON TABLE comments IS 'JIRA issue comments with author and timestamp';
COMMENT ON COLUMN comments.id IS 'JIRA comment ID';
COMMENT ON COLUMN comments.body IS 'Comment text content';
