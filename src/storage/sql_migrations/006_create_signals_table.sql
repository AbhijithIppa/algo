-- Create signals table
-- Stores computed engineering metrics and signals

CREATE TABLE IF NOT EXISTS signals (
    id SERIAL PRIMARY KEY,
    issue_id VARCHAR(50),
    signal_name VARCHAR(100) NOT NULL,
    value NUMERIC,
    metadata JSONB,
    window_start TIMESTAMP,
    window_end TIMESTAMP,
    computed_at TIMESTAMP DEFAULT NOW()
);

-- Add foreign key constraint to issues table (nullable for aggregate signals)
ALTER TABLE signals 
    DROP CONSTRAINT IF EXISTS fk_signals_issue_id;

ALTER TABLE signals 
    ADD CONSTRAINT fk_signals_issue_id 
    FOREIGN KEY (issue_id) 
    REFERENCES issues(issue_id) 
    ON DELETE CASCADE;

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_signals_signal_name ON signals(signal_name);
CREATE INDEX IF NOT EXISTS idx_signals_issue_id ON signals(issue_id);
CREATE INDEX IF NOT EXISTS idx_signals_computed_at ON signals(computed_at);

-- Create composite index for time window queries
CREATE INDEX IF NOT EXISTS idx_signals_window 
    ON signals(window_start, window_end);

-- Create composite index for signal queries by name and time
CREATE INDEX IF NOT EXISTS idx_signals_name_window 
    ON signals(signal_name, window_start, window_end);

-- Create composite index for issue-specific signal queries
CREATE INDEX IF NOT EXISTS idx_signals_issue_name 
    ON signals(issue_id, signal_name);

-- Create GIN index for JSONB metadata field
CREATE INDEX IF NOT EXISTS idx_signals_metadata ON signals USING GIN(metadata);

COMMENT ON TABLE signals IS 'Computed engineering metrics and signals';
COMMENT ON COLUMN signals.issue_id IS 'Issue ID (NULL for aggregate signals like reopen rate)';
COMMENT ON COLUMN signals.signal_name IS 'Name of the signal (e.g., cycle_time, blocked_time, reopen_rate)';
COMMENT ON COLUMN signals.value IS 'Numeric value of the signal';
COMMENT ON COLUMN signals.metadata IS 'Additional signal metadata as JSON';
COMMENT ON COLUMN signals.window_start IS 'Start of time window for time-based signals';
COMMENT ON COLUMN signals.window_end IS 'End of time window for time-based signals';
COMMENT ON COLUMN signals.computed_at IS 'Timestamp when signal was computed';
