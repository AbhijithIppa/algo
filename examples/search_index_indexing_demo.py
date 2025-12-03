"""
Demo script for OpenSearch indexing operations.

This script demonstrates:
1. Indexing a single issue with upsert semantics
2. Bulk indexing multiple issues
3. Error handling with retry queue
4. Circuit breaker functionality
"""

import sys
import os
from datetime import datetime

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.search.search_index import SearchIndex
from src.normalizer.models import NormalizedIssue, User, ChangelogEntry, Comment, SprintEntry


def create_sample_issue(issue_id: str, project: str = "DEMO") -> NormalizedIssue:
    """Create a sample normalized issue for testing."""
    return NormalizedIssue(
        issue_id=issue_id,
        project=project,
        type="Story",
        summary=f"Sample issue {issue_id}",
        description=f"This is a sample issue for demonstration purposes",
        status="In Progress",
        created_at=datetime(2024, 1, 1, 10, 0, 0),
        updated_at=datetime(2024, 1, 15, 14, 30, 0),
        reporter=User(
            id="user1",
            display_name="John Doe",
            email="john.doe@example.com"
        ),
        assignee=User(
            id="user2",
            display_name="Jane Smith",
            email="jane.smith@example.com"
        ),
        labels=["backend", "api"],
        components=["authentication"],
        priority="High",
        resolution=None,
        changelog=[
            ChangelogEntry(
                at=datetime(2024, 1, 5, 9, 0, 0),
                field="status",
                from_val="To Do",
                to_val="In Progress",
                by="user2"
            )
        ],
        comments=[
            Comment(
                id="comment1",
                author="user1",
                created=datetime(2024, 1, 10, 11, 0, 0),
                body="This looks good to me"
            )
        ],
        sprint_history=[
            SprintEntry(
                sprint_id=42,
                entered_at=datetime(2024, 1, 1, 10, 0, 0),
                left_at=None
            )
        ],
        fix_versions=[],
        issue_links=[],
        raw_json={}
    )


def main():
    """Run the demo."""
    print("=" * 60)
    print("OpenSearch Indexing Operations Demo")
    print("=" * 60)
    
    # Initialize SearchIndex
    # Note: This assumes OpenSearch is running on localhost:9200
    # If not available, the demo will show error handling
    print("\n1. Initializing SearchIndex...")
    search_index = SearchIndex(
        host='localhost',
        port=9200,
        index_name='jira_issues_demo',
        create_index=True,
        max_retries=3
    )
    
    # Check health
    print("\n2. Checking OpenSearch health...")
    if search_index.health_check():
        print("   ✓ OpenSearch is healthy")
    else:
        print("   ✗ OpenSearch is not available")
        print("   Note: This demo requires OpenSearch running on localhost:9200")
        print("   You can start it with: docker-compose up opensearch")
        return
    
    # Index a single issue
    print("\n3. Indexing a single issue...")
    issue1 = create_sample_issue("DEMO-1")
    result = search_index.index_issue(issue1)
    if result:
        print(f"   ✓ Successfully indexed issue {issue1.issue_id}")
    else:
        print(f"   ✗ Failed to index issue {issue1.issue_id}")
    
    # Index the same issue again (upsert semantics)
    print("\n4. Re-indexing the same issue (testing upsert)...")
    issue1_updated = create_sample_issue("DEMO-1")
    issue1_updated.summary = "Updated sample issue DEMO-1"
    result = search_index.index_issue(issue1_updated)
    if result:
        print(f"   ✓ Successfully updated issue {issue1_updated.issue_id}")
    else:
        print(f"   ✗ Failed to update issue {issue1_updated.issue_id}")
    
    # Bulk index multiple issues
    print("\n5. Bulk indexing multiple issues...")
    issues = [
        create_sample_issue("DEMO-2"),
        create_sample_issue("DEMO-3"),
        create_sample_issue("DEMO-4"),
        create_sample_issue("DEMO-5"),
    ]
    result = search_index.bulk_index_issues(issues)
    print(f"   ✓ Bulk indexed {result['success']} issues")
    if result['failed'] > 0:
        print(f"   ✗ {result['failed']} issues failed")
    
    # Refresh index to make changes visible
    print("\n6. Refreshing index...")
    search_index.refresh()
    print("   ✓ Index refreshed")
    
    # Check retry queue
    print("\n7. Checking retry queue...")
    queue_size = search_index.get_retry_queue_size()
    print(f"   Retry queue size: {queue_size}")
    
    if queue_size > 0:
        print("\n8. Processing retry queue...")
        result = search_index.process_retry_queue()
        print(f"   ✓ Processed {result['processed']} items")
        print(f"   ✓ {result['success']} succeeded, {result['failed']} failed")
    
    # Verify indexing with a search
    print("\n9. Verifying indexed issues...")
    try:
        search_result = search_index.search(project="DEMO", size=10)
        total = search_result['hits']['total']['value']
        print(f"   ✓ Found {total} issues in the index")
        
        # Show some results
        if total > 0:
            print("\n   Sample indexed issues:")
            for hit in search_result['hits']['hits'][:3]:
                source = hit['_source']
                print(f"   - {source['issue_id']}: {source['summary']}")
    except Exception as e:
        print(f"   ✗ Search failed: {e}")
    
    # Count issues
    print("\n10. Counting issues by status...")
    try:
        in_progress_count = search_index.count_issues(
            project="DEMO",
            status="In Progress"
        )
        print(f"   ✓ Found {in_progress_count} issues in 'In Progress' status")
    except Exception as e:
        print(f"   ✗ Count failed: {e}")
    
    # Cleanup
    print("\n11. Cleaning up demo index...")
    search_index.delete_index()
    print("   ✓ Demo index deleted")
    
    # Close connection
    search_index.close()
    print("\n" + "=" * 60)
    print("Demo completed successfully!")
    print("=" * 60)


if __name__ == "__main__":
    main()
