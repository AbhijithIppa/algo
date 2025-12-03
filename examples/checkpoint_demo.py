"""
Demo script for checkpoint management functionality.

This script demonstrates how to use the checkpoint management methods
in the AnalyticsStore to track synchronization state for JIRA projects.
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.storage.analytics_store import AnalyticsStore
from src.storage.db import DatabaseConnection


def demo_checkpoint_management():
    """Demonstrate checkpoint management operations."""
    print("=" * 60)
    print("Checkpoint Management Demo")
    print("=" * 60)
    
    # Initialize database connection
    db = DatabaseConnection()
    
    try:
        db.initialize_pool()
        print("✓ Database connection established")
        
        # Create analytics store
        store = AnalyticsStore(db=db)
        
        # Demo 1: Initialize checkpoint for a new project
        print("\n1. Initializing checkpoint for new project 'DEMO'...")
        store.initialize_checkpoint('DEMO', sync_type='backfill')
        checkpoint = store.get_checkpoint('DEMO')
        print(f"   Initial checkpoint: {checkpoint}")
        
        # Demo 2: Update checkpoint after processing data
        print("\n2. Updating checkpoint after processing data...")
        new_checkpoint = datetime.now() - timedelta(hours=1)
        store.set_checkpoint(
            'DEMO',
            new_checkpoint,
            sync_type='backfill',
            metadata={'issues_processed': 100, 'pages': 5}
        )
        checkpoint = store.get_checkpoint('DEMO')
        print(f"   Updated checkpoint: {checkpoint}")
        
        # Demo 3: Initialize another project
        print("\n3. Initializing checkpoint for project 'TEST'...")
        store.initialize_checkpoint('TEST', sync_type='delta_poll')
        
        # Demo 4: Get all checkpoints
        print("\n4. Retrieving all project checkpoints...")
        all_checkpoints = store.get_all_checkpoints()
        for cp in all_checkpoints:
            print(f"   Project: {cp['project']}")
            print(f"     Last Updated: {cp['last_updated_at']}")
            print(f"     Last Sync: {cp['last_sync_at']}")
            print(f"     Sync Type: {cp['sync_type']}")
            print(f"     Metadata: {cp['metadata']}")
            print()
        
        # Demo 5: Update checkpoint with webhook sync
        print("5. Simulating webhook update...")
        webhook_time = datetime.now()
        store.set_checkpoint(
            'DEMO',
            webhook_time,
            sync_type='webhook',
            metadata={'event_type': 'jira:issue_updated', 'issue_id': 'DEMO-123'}
        )
        checkpoint = store.get_checkpoint('DEMO')
        print(f"   Checkpoint after webhook: {checkpoint}")
        
        # Demo 6: Try to initialize existing checkpoint (should do nothing)
        print("\n6. Attempting to re-initialize existing checkpoint...")
        store.initialize_checkpoint('DEMO')
        checkpoint = store.get_checkpoint('DEMO')
        print(f"   Checkpoint unchanged: {checkpoint}")
        
        print("\n" + "=" * 60)
        print("✓ Checkpoint management demo completed successfully!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close_pool()
        print("\n✓ Database connection closed")


if __name__ == '__main__':
    demo_checkpoint_management()
