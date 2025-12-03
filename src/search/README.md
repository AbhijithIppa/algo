# Search Module

The search module provides OpenSearch integration for indexing and querying JIRA issues. It enables fast full-text search and filtering capabilities for the analytics system.

## Components

### SearchIndex

The `SearchIndex` class manages the OpenSearch index for JIRA issues, including:
- Index creation with proper field mappings
- Index refresh operations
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

Run the demo script:

```bash
python examples/search_index_demo.py
```

## Requirements

- `opensearch-py>=2.4.0`
- OpenSearch server running (local or remote)

## Next Steps

After setting up the index, you can:
1. Implement indexing operations (task 20)
2. Implement search capabilities (task 21)
3. Integrate with the connector for automatic indexing

## Design Reference

This implementation satisfies:
- **Requirement 14.1**: Index normalized issue data
- **Requirement 14.3**: Enable full-text search on summary and description
- **Requirement 14.4**: Enable filtering by project, status, assignee, sprint, labels
