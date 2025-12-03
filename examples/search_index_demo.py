"""
Demo script for SearchIndex class.

This script demonstrates how to initialize and use the SearchIndex class
for managing OpenSearch indices for JIRA issues, including indexing operations,
bulk indexing, error handling with retry queue, and circuit breaker.
"""

import logging
from datetime import datetime
from src.search.search_index import SearchIndex
from src.normalizer.models import NormalizedIssue, User

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def create_sample_issue(issue_id: str, project: str = 'DEMO') -> NormalizedIssue:
    """Create a sample normalized issue for testing."""
    return NormalizedIssue(
        issue_id=issue_id,
        project=project,
        type='Story',
        summary=f'Sample issue {issue_id}',
        description=f'This is a sample issue for demonstration purposes',
        status='To Do',
        created_at=datetime.now(),
        updated_at=datetime.now(),
        reporter=User(id='user1', display_name='John Doe', email='john@example.com'),
        assignee=User(id='user2', display_name='Jane Smith', email='jane@example.com'),
        labels=['demo', 'sample'],
        components=['backend'],
        priority='Medium',
        resolution=None,
        changelog=[],
        comments=[],
        sprint_history=[],
        fix_versions=[],
        issue_links=[],
        raw_json={}
    )


def main():
    """Demonstrate SearchIndex usage."""
    
    logger.info("=== SearchIndex Demo ===")
    
    # Initialize SearchIndex (will create index if it doesn't exist)
    logger.info("\n1. Initializing SearchIndex...")
    search_index = SearchIndex(
        host='localhost',
        port=9200,
        index_name='jira_issues_demo',
        create_index=True,
        max_retries=3
    )
    
    # Check OpenSearch health
    logger.info("\n2. Checking OpenSearch health...")
    if search_index.health_check():
        logger.info("✓ OpenSearch is healthy and accessible")
    else:
        logger.error("✗ OpenSearch is not accessible")
        return
    
    # Display index mapping
    logger.info("\n3. Index mapping configuration:")
    mapping = search_index.get_index_mapping()
    logger.info(f"Number of fields: {len(mapping['mappings']['properties'])}")
    logger.info("Field types:")
    for field, config in mapping['mappings']['properties'].items():
        field_type = config.get('type', 'nested')
        logger.info(f"  - {field}: {field_type}")
    
    # Index a single issue (upsert semantics)
    logger.info("\n4. Indexing a single issue...")
    issue1 = create_sample_issue('DEMO-1')
    if search_index.index_issue(issue1):
        logger.info("✓ Issue DEMO-1 indexed successfully")
    else:
        logger.error("✗ Failed to index issue DEMO-1")
    
    # Index the same issue again (should update, not duplicate)
    logger.info("\n5. Re-indexing the same issue (testing upsert)...")
    issue1_updated = create_sample_issue('DEMO-1')
    issue1_updated.status = 'In Progress'
    if search_index.index_issue(issue1_updated):
        logger.info("✓ Issue DEMO-1 updated successfully")
    
    # Bulk index multiple issues
    logger.info("\n6. Bulk indexing multiple issues...")
    issues = [
        create_sample_issue('DEMO-2'),
        create_sample_issue('DEMO-3'),
        create_sample_issue('DEMO-4'),
        create_sample_issue('DEMO-5'),
    ]
    result = search_index.bulk_index_issues(issues)
    logger.info(f"✓ Bulk indexing complete: {result['success']} succeeded, {result['failed']} failed")
    
    # Check retry queue
    logger.info("\n7. Checking retry queue...")
    queue_size = search_index.get_retry_queue_size()
    logger.info(f"Retry queue size: {queue_size}")
    
    if queue_size > 0:
        logger.info("Processing retry queue...")
        retry_result = search_index.process_retry_queue()
        logger.info(f"✓ Processed {retry_result['processed']} items: "
                   f"{retry_result['success']} succeeded, {retry_result['failed']} failed")
    
    # Refresh the index
    logger.info("\n8. Refreshing index...")
    try:
        search_index.refresh()
        logger.info("✓ Index refreshed successfully")
    except Exception as e:
        logger.error(f"✗ Failed to refresh index: {e}")
    
    # Demonstrate search capabilities
    logger.info("\n9. Demonstrating search capabilities...")
    
    # Full-text search
    logger.info("\n9a. Full-text search on summary and description:")
    try:
        results = search_index.search_by_text('sample', size=5)
        logger.info(f"Found {results['hits']['total']['value']} issues matching 'sample'")
        for hit in results['hits']['hits']:
            logger.info(f"  - {hit['_id']}: {hit['_source']['summary']} (score: {hit['_score']})")
    except Exception as e:
        logger.error(f"✗ Search failed: {e}")
    
    # Filter by project and status
    logger.info("\n9b. Filtering by project and status:")
    try:
        results = search_index.filter_issues(project='DEMO', status='To Do', size=10)
        logger.info(f"Found {results['hits']['total']['value']} issues in project DEMO with status 'To Do'")
        for hit in results['hits']['hits']:
            logger.info(f"  - {hit['_id']}: {hit['_source']['status']}")
    except Exception as e:
        logger.error(f"✗ Filter failed: {e}")
    
    # Combined text search and filters
    logger.info("\n9c. Combined text search with filters:")
    try:
        results = search_index.search(
            query_text='sample',
            project='DEMO',
            status='To Do',
            labels=['demo'],
            size=5
        )
        logger.info(f"Found {results['hits']['total']['value']} issues matching all criteria")
        for hit in results['hits']['hits']:
            logger.info(f"  - {hit['_id']}: {hit['_source']['summary']}")
    except Exception as e:
        logger.error(f"✗ Combined search failed: {e}")
    
    # Count issues
    logger.info("\n9d. Counting issues by criteria:")
    try:
        count = search_index.count_issues(project='DEMO')
        logger.info(f"Total issues in project DEMO: {count}")
        
        count_todo = search_index.count_issues(project='DEMO', status='To Do')
        logger.info(f"Issues in 'To Do' status: {count_todo}")
    except Exception as e:
        logger.error(f"✗ Count failed: {e}")
    
    # Pagination example
    logger.info("\n9e. Pagination example:")
    try:
        # Get first page
        page1 = search_index.search(project='DEMO', from_=0, size=2)
        logger.info(f"Page 1: {len(page1['hits']['hits'])} results")
        for hit in page1['hits']['hits']:
            logger.info(f"  - {hit['_id']}")
        
        # Get second page
        page2 = search_index.search(project='DEMO', from_=2, size=2)
        logger.info(f"Page 2: {len(page2['hits']['hits'])} results")
        for hit in page2['hits']['hits']:
            logger.info(f"  - {hit['_id']}")
    except Exception as e:
        logger.error(f"✗ Pagination failed: {e}")
    
    # Display circuit breaker status
    logger.info("\n10. Circuit breaker status:")
    logger.info(f"State: {search_index.circuit_breaker.current_state}")
    logger.info(f"Failure count: {search_index.circuit_breaker.fail_counter}")
    
    # Clean up (optional - uncomment to delete the demo index)
    # logger.info("\n11. Cleaning up demo index...")
    # if search_index.delete_index():
    #     logger.info("✓ Demo index deleted")
    
    # Close connection
    logger.info("\n11. Closing connection...")
    search_index.close()
    logger.info("✓ Connection closed")
    
    logger.info("\n=== Demo Complete ===")


if __name__ == '__main__':
    main()
