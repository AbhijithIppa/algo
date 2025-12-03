"""
Demo script showing how to use the AnalyticsStore.

This script demonstrates the basic usage of the AnalyticsStore class
for storing normalized JIRA data.
"""

import os
from datetime import datetime
from src.storage.analytics_store import AnalyticsStore
from src.storage.db import DatabaseConnection
from src.normalizer.models import (
    NormalizedIssue,
    User,
    ChangelogEntry,
    Comment,
    SprintEntry,
)


def create_sample_issue() -> NormalizedIssue:
    """Create a sample normalized issue for demonstration."""
    return NormalizedIssue(
        issue_id="DEMO-123",
        project="DEMO",
        type="Story",
        summary="Implement analytics store",
        description="Create a robust analytics store for JIRA data",
        status="In Progress",
        created_at=datetime(2024, 1, 1, 10, 0, 0),
        updated_at=datetime(2024, 1, 5, 15, 30, 0),
        reporter=User(
            id="user1",
            display_name="Alice Developer",
            email="alice@example.com"
        ),
        assignee=User(
            id="user2",
            display_name="Bob Engineer",
            email="bob@example.com"
        ),
        labels=["backend", "database", "analytics"],
        components=["storage", "api"],
        priority="High",
        resolution=None,
        changelog=[
            ChangelogEntry(
                at=datetime(2024, 1, 2, 9, 0, 0),
                field="status",
                from_val="To Do",
                to_val="In Progress",
                by="user2"
            ),
            ChangelogEntry(
                at=datetime(2024, 1, 3, 14, 0, 0),
                field="assignee",
                from_val="user1",
                to_val="user2",
                by="user1"
            ),
        ],
        comments=[
            Comment(
                id="comment1",
                author="user1",
                created=datetime(2024, 1, 2, 10, 0, 0),
                body="Starting work on this issue"
            ),
            Comment(
                id="comment2",
                author="user2",
                created=datetime(2024, 1, 4, 11, 30, 0),
                body="Making good progress, should be done soon"
            ),
        ],
        sprint_history=[
            SprintEntry(
                sprint_id=1,
                entered_at=datetime(2024, 1, 1, 9, 0, 0),
                left_at=None
            )
        ],
        fix_versions=[],
        issue_links=[],
        raw_json={
            "key": "DEMO-123",
            "fields": {
                "summary": "Implement analytics store",
                "issuetype": {"name": "Story"}
            }
        }
    )


def demo_basic_operations():
    """Demonstrate basic AnalyticsStore operations."""
    print("=" * 60)
    print("AnalyticsStore Demo - Basic Operations")
    print("=" * 60)
    
    # Note: This demo requires a running PostgreSQL database
    # with the schema created by running migrations
    
    try:
        # Initialize database connection
        db = DatabaseConnection()
        db.initialize_pool()
        
        # Create analytics store
        store = AnalyticsStore(db=db)
        
        # Create sample issue
        issue = create_sample_issue()
        
        print(f"\n1. Storing issue: {issue.issue_id}")
        print(f"   - Project: {issue.project}")
        print(f"   - Type: {issue.type}")
        print(f"   - Status: {issue.status}")
        print(f"   - Changelogs: {len(issue.changelog)}")
        print(f"   - Comments: {len(issue.comments)}")
        
        # Store the complete issue with all related data
        store.store_normalized_issue(issue)
        print("   ✓ Issue stored successfully")
        
        # Retrieve the issue
        print(f"\n2. Retrieving issue: {issue.issue_id}")
        stored_issue = store.get_issue(issue.issue_id)
        if stored_issue:
            print(f"   ✓ Found issue: {stored_issue['issue_id']}")
            print(f"   - Summary: {stored_issue['summary']}")
            print(f"   - Status: {stored_issue['status']}")
        else:
            print("   ✗ Issue not found")
        
        # Count issues
        print(f"\n3. Counting issues")
        total_count = store.count_issues()
        print(f"   - Total issues: {total_count}")
        
        specific_count = store.count_issues(issue_id=issue.issue_id)
        print(f"   - Issues with ID {issue.issue_id}: {specific_count}")
        
        # Demonstrate transaction support
        print(f"\n4. Using transactions")
        with store.transaction() as conn:
            # Update issue status
            issue.status = "Done"
            issue.resolution = "Fixed"
            store.upsert_issue(issue, conn=conn)
            
            # Add a new changelog entry
            new_changelog = [
                ChangelogEntry(
                    at=datetime(2024, 1, 6, 16, 0, 0),
                    field="status",
                    from_val="In Progress",
                    to_val="Done",
                    by="user2"
                )
            ]
            store.insert_changelogs(new_changelog, issue.issue_id, conn=conn)
            print("   ✓ Transaction completed successfully")
        
        # Insert signals
        print(f"\n5. Storing computed signals")
        signals = [
            {
                'issue_id': issue.issue_id,
                'signal_name': 'cycle_time',
                'value': 96.5,  # hours
                'metadata': {'unit': 'hours'},
                'window_start': datetime(2024, 1, 1),
                'window_end': datetime(2024, 1, 6)
            }
        ]
        store.insert_signals(signals)
        print("   ✓ Signals stored successfully")
        
        print("\n" + "=" * 60)
        print("Demo completed successfully!")
        print("=" * 60)
        
        # Clean up
        db.close_pool()
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        print("\nNote: This demo requires:")
        print("  1. PostgreSQL running (see docker-compose.yml)")
        print("  2. Database schema created (run migrations)")
        print("  3. Environment variables configured (see .env.example)")


def demo_batch_operations():
    """Demonstrate batch operations with AnalyticsStore."""
    print("\n" + "=" * 60)
    print("AnalyticsStore Demo - Batch Operations")
    print("=" * 60)
    
    try:
        db = DatabaseConnection()
        db.initialize_pool()
        store = AnalyticsStore(db=db)
        
        # Create multiple issues
        issues = []
        for i in range(1, 6):
            issue = NormalizedIssue(
                issue_id=f"BATCH-{i}",
                project="BATCH",
                type="Task",
                summary=f"Batch task {i}",
                description=f"Description for task {i}",
                status="To Do",
                created_at=datetime(2024, 1, i, 10, 0, 0),
                updated_at=datetime(2024, 1, i, 10, 0, 0),
                reporter=User(id="user1", display_name="Reporter"),
                assignee=None,
                labels=[],
                components=[],
                priority="Medium",
                resolution=None,
                changelog=[],
                comments=[],
                sprint_history=[],
                fix_versions=[],
                issue_links=[],
                raw_json={}
            )
            issues.append(issue)
        
        print(f"\nStoring {len(issues)} issues in a transaction...")
        
        with store.transaction() as conn:
            for issue in issues:
                store.upsert_issue(issue, conn=conn)
        
        print(f"✓ Stored {len(issues)} issues successfully")
        
        # Count total issues
        total = store.count_issues()
        print(f"✓ Total issues in database: {total}")
        
        db.close_pool()
        
    except Exception as e:
        print(f"✗ Error: {e}")


if __name__ == "__main__":
    print("\nJIRA Analytics PoC - AnalyticsStore Demo\n")
    
    # Check if database is configured
    if not os.getenv('DB_HOST'):
        print("⚠️  Database not configured!")
        print("\nTo run this demo:")
        print("  1. Start PostgreSQL: docker-compose up -d postgres")
        print("  2. Run migrations: python run_migrations.py")
        print("  3. Set environment variables (see .env.example)")
        print("\nRunning demo with mock data (will fail gracefully)...\n")
    
    demo_basic_operations()
    # demo_batch_operations()  # Uncomment to run batch demo
