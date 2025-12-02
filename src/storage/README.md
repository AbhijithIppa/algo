# Database Storage Layer

This module handles PostgreSQL database operations for the JIRA Analytics PoC.

## Components

- **db.py**: Database connection module with psycopg2 connection pooling
- **migrations.py**: Migration runner for applying database schema changes
- **migrations/**: SQL migration files

## Database Schema

The analytics store consists of 7 tables:

1. **issues**: Normalized JIRA issue data with core fields and raw JSON
2. **changelogs**: Issue changelog history for field changes
3. **comments**: Issue comments with author and timestamp
4. **sprints**: Sprint information
5. **issue_sprint_history**: Many-to-many relationship between issues and sprints
6. **signals**: Computed engineering metrics and signals
7. **sync_checkpoints**: Synchronization state for incremental data ingestion

## Running Migrations

### Prerequisites

Make sure PostgreSQL is running. If using Docker:

```bash
docker-compose up -d postgres
```

### Check Migration Status

```bash
python -m src.storage.migrations status
```

### Apply All Pending Migrations

```bash
python -m src.storage.migrations migrate
```

### Dry Run (Preview Changes)

```bash
python -m src.storage.migrations migrate --dry-run
```

### Rollback Last Migration

```bash
python -m src.storage.migrations rollback
```

**Note**: Rollback only removes the tracking record. For production use, implement proper down migrations.

## Environment Variables

Configure database connection via environment variables:

```bash
DB_HOST=localhost          # Database host
DB_PORT=5432              # Database port
DB_NAME=jira_analytics    # Database name
DB_USER=analytics_user    # Database user
DB_PASSWORD=analytics_pass # Database password
```

## Usage in Code

```python
from src.storage import get_db, close_db

# Get database connection
db = get_db()

# Execute a query
results = db.execute_query("SELECT * FROM issues WHERE project = %s", ('PROJ1',))

# Execute an update
rows_affected = db.execute_update(
    "UPDATE issues SET status = %s WHERE issue_id = %s",
    ('Done', 'PROJ-123')
)

# Use context manager for transactions
with db.get_cursor(commit=True) as cur:
    cur.execute("INSERT INTO issues (...) VALUES (...)")
    cur.execute("INSERT INTO changelogs (...) VALUES (...)")
    # Both queries committed together

# Close connection pool when done
close_db()
```

## Connection Pooling

The database module uses psycopg2's SimpleConnectionPool:

- **Min connections**: 1 (configurable)
- **Max connections**: 10 (configurable)
- **Automatic connection reuse**: Connections are returned to pool after use
- **Health checks**: Built-in health check method for monitoring

## Migration Files

Migration files are SQL scripts in `migrations/` directory:

- Named with numeric prefix for ordering: `001_create_issues_table.sql`
- Applied in alphabetical order
- Tracked in `schema_migrations` table
- Idempotent: Safe to run multiple times

## Adding New Migrations

1. Create a new SQL file in `migrations/` directory
2. Use next sequential number: `008_add_new_feature.sql`
3. Write SQL statements (CREATE TABLE, ALTER TABLE, etc.)
4. Run `python -m src.storage.migrations migrate`

Example migration file:

```sql
-- 008_add_issue_attachments.sql
CREATE TABLE IF NOT EXISTS issue_attachments (
    id SERIAL PRIMARY KEY,
    issue_id VARCHAR(50) NOT NULL REFERENCES issues(issue_id),
    filename VARCHAR(255) NOT NULL,
    url TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_attachments_issue_id 
    ON issue_attachments(issue_id);
```

## Testing

Run unit tests for the database module:

```bash
pytest tests/test_storage_db.py -v
```

## Troubleshooting

### Connection Refused

If you get "connection refused" errors:

1. Check PostgreSQL is running: `docker-compose ps postgres`
2. Verify environment variables are set correctly
3. Check network connectivity: `docker-compose exec postgres pg_isready`

### Migration Already Applied

If a migration fails partway through:

1. Check `schema_migrations` table to see what's recorded
2. Manually fix the database state if needed
3. Remove the migration record: `DELETE FROM schema_migrations WHERE migration_name = '...'`
4. Re-run migrations

### Pool Exhausted

If you get "pool exhausted" errors:

1. Increase `max_connections` when initializing DatabaseConnection
2. Ensure connections are properly released (use context managers)
3. Check for connection leaks in your code
