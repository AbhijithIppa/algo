# Search Module

The search module provides OpenSearch integration for indexing and querying JIRA issues. It enables fast full-text search and filtering capabilities for the analytics system.

## Components

### SearchIndex

The `SearchIndex` class manages the OpenSearch index for JIRA issues, including:
- Index creation with proper field mappings
- Index refresh operations
- Single issue indexing with upsert semantics
- Bulk indexing for batch operations
- Error handling with retry queue
- Circuit breaker for connection failures
- Connection management
- Health checks

## Usage

### Basic Initialization

```python
from src.search import SearchIndex

# Initialize with default settings (from environment variables)
search_index = SearchIndex()

# Initialize with custom settings
search_index = SearchIndex(
    host='localhost',
    port=9200,
    index_name='jira_issues',
    create_index=True
)
```

### Environment Variables

The SearchIndex class uses the following environment variables:

- `OPENSEARCH_HOST`: OpenSearch host (default: 'localhost')
- `OPENSEARCH_PORT`: OpenSearch port (default: 9200)
- `OPENSEARCH_INDEX_NAME`: Index name (default: 'jira_issues')

### Index Management

```python
# Create index if it doesn't exist
search_index.create_index_if_not_exists()

# Refresh index to make recent changes searchable
search_index.refresh()

# Delete index (for testing/cleanup)
search_index.delete_index()

# Check OpenSearch health
if search_index.health_check():
    print("OpenSearch is healthy")
```

### Index Mapping

The index mapping defines the following fields:

**Keyword Fields** (exact matching, filtering):
- `issue_id`: Issue key (e.g., PROJ-123)
- `project`: Project key
- `type`: Issue type (Story, Bug, Task)
- `status`: Current status
- `labels`: Array of labels
- `components`: Array of components
- `priority`: Issue priority
- `resolution`: Resolution status

**Text Fields** (full-text search):
- `summary`: Issue title/summary
- `description`: Issue description

**Date Fields**:
- `created_at`: Creation timestamp
- `updated_at`: Last update timestamp

**Nested Objects**:
- `reporter`: User who reported the issue (id, display_name, email)
- `assignee`: User assigned to the issue (id, display_name, email)

**Integer Fields**:
- `sprint_ids`: Array of sprint IDs

## Index Settings

The index is configured with:
- 1 shard (suitable for PoC, adjust for production)
- 0 replicas (suitable for single-node setup)
- 1 second refresh interval

## Error Handling

The SearchIndex class handles common OpenSearch errors:

- **RequestError**: Invalid index configuration or mapping
- **OpenSearchException**: Connection or cluster issues
- **Index Already Exists**: Gracefully skips creation

All errors are logged with appropriate context.

## Testing

Run the unit tests:

```bash
pytest tests/test_search_index.py -v
```

Run the demo scripts:

```bash
# Basic search demo
python examples/search_index_demo.py

# Indexing operations demo
python examples/search_index_indexing_demo.py
```

## Requirements

- `opensearch-py>=2.4.0`
- `pybreaker>=1.0.0` (for circuit breaker)
- OpenSearch server running (local or remote)

## Indexing Operations

The SearchIndex provides robust indexing capabilities with error handling and resilience features.

### Single Issue Indexing

Index individual issues with automatic upsert semantics:

```python
from src.normalizer.models import NormalizedIssue

# Index a single issue
issue = NormalizedIssue(...)
success = search_index.index_issue(issue)

if success:
    print(f"Successfully indexed {issue.issue_id}")
else:
    print(f"Failed to index {issue.issue_id}, added to retry queue")
```

**Features:**
- **Upsert semantics**: Uses issue_id as document ID, automatically updates existing documents
- **Circuit breaker protection**: Prevents cascading failures during connection issues
- **Automatic retry**: Failed operations are added to retry queue
- **Error handling**: Handles connection errors, OpenSearch exceptions, and timeouts

### Bulk Indexing

Efficiently index multiple issues in a single operation:

```python
# Bulk index multiple issues
issues = [issue1, issue2, issue3, issue4, issue5]
result = search_index.bulk_index_issues(issues)

print(f"Successfully indexed: {result['success']}")
print(f"Failed to index: {result['failed']}")
```

**Features:**
- Uses OpenSearch's `helpers.bulk()` API for efficiency
- Partial success: Successfully indexed items are committed even if some fail
- Failed items automatically added to retry queue
- Returns detailed success/failure counts

### Retry Queue Management

Handle failed indexing operations:

```python
# Check retry queue size
queue_size = search_index.get_retry_queue_size()
print(f"Items in retry queue: {queue_size}")

# Process retry queue (retry failed operations)
if queue_size > 0:
    result = search_index.process_retry_queue(max_items=10)
    print(f"Processed: {result['processed']}")
    print(f"Succeeded: {result['success']}")
    print(f"Failed: {result['failed']}")

# Clear retry queue (discard failed operations)
cleared = search_index.clear_retry_queue()
print(f"Cleared {cleared} items from retry queue")
```

**Retry Logic:**
- Maximum 3 retries per item (configurable via `max_retries` parameter)
- Items exceeding max retries are dropped and logged
- Thread-safe queue operations
- Can process queue in batches or all at once

### Circuit Breaker

The circuit breaker protects against cascading failures:

```python
# Circuit breaker is automatically used by index_issue() and bulk_index_issues()
# Check circuit breaker state
print(f"Circuit breaker state: {search_index.circuit_breaker.current_state}")
# States: 0=closed (normal), 1=open (blocking), 2=half-open (testing)

# Circuit breaker configuration (set during initialization)
search_index = SearchIndex(
    circuit_breaker_fail_max=5,      # Open after 5 failures
    circuit_breaker_timeout=60       # Try to close after 60 seconds
)
```

**How it works:**
- Tracks consecutive failures
- Opens after `fail_max` failures (default: 5)
- Blocks all requests while open
- Automatically attempts to close after `timeout` seconds (default: 60)
- Failed operations are added to retry queue

## Search Capabilities

The SearchIndex provides comprehensive search functionality:

#### Full-Text Search

Search across summary and description fields:

```python
# Simple text search
results = search_index.search_by_text('authentication bug', size=10)

# Access results
total = results['hits']['total']['value']
for hit in results['hits']['hits']:
    issue_id = hit['_id']
    summary = hit['_source']['summary']
    score = hit['_score']
    print(f"{issue_id}: {summary} (score: {score})")
```

#### Filtering

Filter issues by specific criteria:

```python
# Filter by project and status
results = search_index.filter_issues(
    project='PROJ',
    status='In Progress',
    size=20
)

# Filter by assignee
results = search_index.filter_issues(
    assignee_id='user123',
    from_=0,
    size=10
)

# Filter by sprint
results = search_index.filter_issues(
    sprint_id=42,
    status='Done'
)

# Filter by labels (all labels must match)
results = search_index.filter_issues(
    labels=['bug', 'urgent'],
    project='PROJ'
)
```

#### Combined Search and Filtering

Combine full-text search with filters:

```python
# Search for text AND filter by criteria
results = search_index.search(
    query_text='login authentication',
    project='PROJ',
    status='To Do',
    assignee_id='user123',
    sprint_id=42,
    labels=['security', 'high-priority'],
    from_=0,
    size=10
)
```

#### Counting Issues

Count issues without retrieving documents (more efficient):

```python
# Count all issues in a project
count = search_index.count_issues(project='PROJ')

# Count with filters
count = search_index.count_issues(
    project='PROJ',
    status='In Progress',
    assignee_id='user123'
)
```

#### Pagination

Navigate through large result sets:

```python
# Get first page (results 0-9)
page1 = search_index.search(
    project='PROJ',
    from_=0,
    size=10
)

# Get second page (results 10-19)
page2 = search_index.search(
    project='PROJ',
    from_=10,
    size=10
)

# Calculate total pages
total = page1['hits']['total']['value']
page_size = 10
total_pages = (total + page_size - 1) // page_size
```

### Query Builder

The search functionality uses OpenSearch's bool query for complex queries:

- **Full-text search**: Uses `multi_match` query on summary (boosted 2x) and description
- **Filters**: Uses `term` filters for exact matches on keyword fields
- **Labels**: Each label is a separate filter (AND logic - all must match)
- **Sorting**: Results sorted by `updated_at` descending by default

### Error Handling

Search operations handle errors gracefully:

```python
from opensearchpy import exceptions as opensearch_exceptions

try:
    results = search_index.search(query_text='test')
except opensearch_exceptions.OpenSearchException as e:
    print(f"Search failed: {e}")
```

### Circuit Breaker and Retry Queue

The SearchIndex includes resilience features:

```python
# Check circuit breaker status
print(f"Circuit breaker state: {search_index.circuit_breaker.current_state}")

# Check retry queue size
queue_size = search_index.get_retry_queue_size()
print(f"Items in retry queue: {queue_size}")

# Process failed operations
if queue_size > 0:
    result = search_index.process_retry_queue(max_items=10)
    print(f"Processed {result['processed']} items")

# Clear retry queue
cleared = search_index.clear_retry_queue()
```

## Next Steps

After implementing search capabilities, you can:
1. Integrate with the connector for automatic indexing
2. Build dashboard query layer on top of search
3. Add more advanced search features (aggregations, highlighting, etc.)

## Design Reference

This implementation satisfies:
- **Requirement 14.1**: Index normalized issue data
- **Requirement 14.3**: Enable full-text search on summary and description
- **Requirement 14.4**: Enable filtering by project, status, assignee, sprint, labels
