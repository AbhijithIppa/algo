# AnalyticsStore Implementation

## Overview

The `AnalyticsStore` class provides a high-level interface for persisting normalized JIRA data to PostgreSQL. It handles idempotent upserts, batch operations, and transaction management.

## Features

### Core Operations

1. **Issue Management**
   - `upsert_issue()` - Insert or update issues with ON CONFLICT handling
   - `get_issue()` - Retrieve issue by ID
   - `count_issues()` - Count issues with optional filtering

2. **Changelog Management**
   - `insert_changelogs()` - Batch insert changelog entries
   - Automatic duplicate handling via unique constraints

3. **Comment Management**
   - `insert_comments()` - Batch insert comments
   - Upsert semantics for duplicate comment IDs

4. **Sprint Management**
   - `upsert_sprint()` - Insert or update sprint information
   - `insert_sprint_history()` - Track issue-sprint relationships over time

5. **Signal Management**
   - `insert_signals()` - Store computed metrics and signals
   - Support for both issue-specific and aggregate signals

6. **Checkpoint Management**
   - `get_checkpoint()` - Get checkpoint timestamp for a project
   - `set_checkpoint()` - Set checkpoint timestamp with metadata
   - `initialize_checkpoint()` - Initialize checkpoint for new projects
   - `get_all_checkpoints()` - Retrieve all project checkpoints

7. **Transaction Support**
   - `transaction()` - Context manager for atomic operations
   - Automatic commit/rollback handling

### Convenience Methods

- `store_normalized_issue()` - Store a complete issue with all related data in a single transaction

## Usage Examples

### Basic Usage

```python
from src.storage.analytics_store import AnalyticsStore
from src.normalizer.models import NormalizedIssue, User

# Initialize store
store = AnalyticsStore()

# Create a normalized issue
issue = NormalizedIssue(
    issue_id="PROJ-123",
    project="PROJ",
    type="Story",
    summary="Example issue",
    status="In Progress",
    created_at=datetime.now(),
    updated_at=datetime.now(),
    reporter=User(id="user1", display_name="Alice"),
    # ... other fields
)

# Store the issue
store.upsert_issue(issue)
```

### Using Transactions

```python
# Store multiple related entities atomically
with store.transaction() as conn:
    store.upsert_issue(issue, conn=conn)
    store.insert_changelogs(issue.changelog, issue.issue_id, conn=conn)
    store.insert_comments(issue.comments, issue.issue_id, conn=conn)
```

### Batch Operations

```python
# Store multiple issues efficiently
with store.transaction() as conn:
    for issue in issues:
        store.upsert_issue(issue, conn=conn)
```

### Storing Signals

```python
signals = [
    {
        'issue_id': 'PROJ-123',
        'signal_name': 'cycle_time',
        'value': 24.5,
        'metadata': {'unit': 'hours'},
        'window_start': datetime(2024, 1, 1),
        'window_end': datetime(2024, 1, 31)
    }
]
store.insert_signals(signals)
```

### Managing Checkpoints

```python
# Initialize checkpoint for a new project
store.initialize_checkpoint('PROJ', sync_type='backfill')

# Get current checkpoint
checkpoint = store.get_checkpoint('PROJ')
print(f"Last sync: {checkpoint}")

# Update checkpoint after processing data
from datetime import datetime
new_checkpoint = datetime.now()
store.set_checkpoint(
    'PROJ',
    new_checkpoint,
    sync_type='delta_poll',
    metadata={'issues_processed': 50, 'pages': 3}
)

# Get all project checkpoints
all_checkpoints = store.get_all_checkpoints()
for cp in all_checkpoints:
    print(f"{cp['project']}: {cp['last_updated_at']}")
```

## Design Decisions

### Idempotent Operations

All write operations are designed to be idempotent:
- Issues use `ON CONFLICT DO UPDATE` on `issue_id`
- Changelogs use `ON CONFLICT DO NOTHING` with unique constraint
- Comments use `ON CONFLICT DO UPDATE` on comment `id`
- Sprints use `ON CONFLICT DO UPDATE` on `sprint_id`
- Sprint history uses `ON CONFLICT DO NOTHING` with unique constraint

This ensures that duplicate events (from webhooks, backfill, or delta polling) don't create duplicate records.

### Batch Operations

The store uses `psycopg2.extras.execute_batch()` for efficient batch inserts:
- Reduces round trips to the database
- Improves performance for large datasets
- Maintains transaction atomicity

### Transaction Management

The `transaction()` context manager provides:
- Automatic commit on success
- Automatic rollback on error
- Connection pooling integration
- Proper resource cleanup

### Connection Handling

Methods accept an optional `conn` parameter:
- If provided, uses the given connection (for transactions)
- If not provided, creates a new connection from the pool
- Allows flexible usage patterns

## Error Handling

The store implements comprehensive error handling:
- Database errors are logged with context
- Transactions automatically rollback on errors
- Empty lists are handled gracefully (no-op)
- Foreign key violations are logged

## Testing

The implementation includes comprehensive unit tests:
- Mock-based tests for all operations
- Transaction behavior verification
- Edge case handling (empty lists, None values)
- Connection management testing

Run tests with:
```bash
python -m pytest tests/test_analytics_store.py -v
```

## Requirements Validation

This implementation satisfies the following requirements:
- **2.3**: Checkpoint persistence with high-watermark timestamp
- **4.2**: Checkpoint updates for incremental sync
- **13.1**: Issues table with all required fields
- **13.2**: Changelogs table with unique constraint
- **13.3**: Comments table with batch insert
- **13.4**: Sprints and sprint history tables
- **13.5**: Signals table for computed metrics

## Related Files

- `src/storage/analytics_store.py` - Main implementation
- `src/storage/db.py` - Database connection pooling
- `src/normalizer/models.py` - Data models
- `tests/test_analytics_store.py` - Unit tests
- `examples/analytics_store_demo.py` - Usage examples
- `examples/checkpoint_demo.py` - Checkpoint management demo
