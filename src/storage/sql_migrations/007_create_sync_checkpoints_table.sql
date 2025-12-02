-- Create sync_checkpoints table
-- Stores synchronization state for incremental data ingestion

CREATE TABLE IF NOT EXISTS sync_checkpoints (
    project VARCHAR(20) PRIMARY KEY,
    last_updated_at TIMESTAMP NOT NULL,
    last_sync_at TIMESTAMP DEFAULT NOW(),
    sync_type VARCHAR(50),
    metadata JSONB
);

-- Create indexes for performance
CREATE INDEX IF NOT EXISTS idx_sync_checkpoints_last_updated 
    ON sync_checkpoints(last_updated_at);

CREATE INDEX IF NOT EXISTS idx_sync_checkpoints_last_sync 
    ON sync_checkpoints(last_sync_at);

CREATE INDEX IF NOT EXISTS idx_sync_checkpoints_sync_type 
    ON sync_checkpoints(sync_type);

-- Create GIN index for JSONB metadata field
CREATE INDEX IF NOT EXISTS idx_sync_checkpoints_metadata 
    ON sync_checkpoints USING GIN(metadata);

COMMENT ON TABLE sync_checkpoints IS 'Synchronization state for incremental data ingestion';
COMMENT ON COLUMN sync_checkpoints.project IS 'JIRA project key';
COMMENT ON COLUMN sync_checkpoints.last_updated_at IS 'Timestamp of most recently processed issue update';
COMMENT ON COLUMN sync_checkpoints.last_sync_at IS 'Timestamp when sync was last performed';
COMMENT ON COLUMN sync_checkpoints.sync_type IS 'Type of sync (backfill, webhook, delta_poll)';
COMMENT ON COLUMN sync_checkpoints.metadata IS 'Additional sync metadata as JSON';
