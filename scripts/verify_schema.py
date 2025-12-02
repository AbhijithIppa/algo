#!/usr/bin/env python3
"""Verify database schema is correctly set up."""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.storage import get_db, close_db


def verify_schema():
    """Verify all tables and indexes exist."""
    print("=" * 60)
    print("Database Schema Verification")
    print("=" * 60)
    print()
    
    db = get_db()
    
    try:
        # Check database connection
        print("Checking database connection...")
        if not db.health_check():
            print("✗ Database connection failed")
            return False
        print("✓ Database connection successful")
        print()
        
        # Expected tables
        expected_tables = [
            'issues',
            'changelogs',
            'comments',
            'sprints',
            'issue_sprint_history',
            'signals',
            'sync_checkpoints',
            'schema_migrations',
        ]
        
        # Check tables exist
        print("Checking tables...")
        with db.get_cursor(commit=False) as cur:
            cur.execute("""
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """)
            tables = [row['table_name'] for row in cur.fetchall()]
        
        missing_tables = set(expected_tables) - set(tables)
        extra_tables = set(tables) - set(expected_tables)
        
        for table in expected_tables:
            if table in tables:
                print(f"  ✓ {table}")
            else:
                print(f"  ✗ {table} (missing)")
        
        if extra_tables:
            print()
            print("Additional tables found:")
            for table in extra_tables:
                print(f"  • {table}")
        
        print()
        
        # Check indexes
        print("Checking indexes...")
        with db.get_cursor(commit=False) as cur:
            cur.execute("""
                SELECT 
                    tablename,
                    indexname
                FROM pg_indexes
                WHERE schemaname = 'public'
                ORDER BY tablename, indexname
            """)
            indexes = cur.fetchall()
        
        index_count = len(indexes)
        print(f"  Found {index_count} indexes")
        
        # Group by table
        indexes_by_table = {}
        for idx in indexes:
            table = idx['tablename']
            if table not in indexes_by_table:
                indexes_by_table[table] = []
            indexes_by_table[table].append(idx['indexname'])
        
        for table in sorted(indexes_by_table.keys()):
            print(f"  {table}: {len(indexes_by_table[table])} indexes")
        
        print()
        
        # Check foreign keys
        print("Checking foreign key constraints...")
        with db.get_cursor(commit=False) as cur:
            cur.execute("""
                SELECT
                    tc.table_name,
                    tc.constraint_name,
                    kcu.column_name,
                    ccu.table_name AS foreign_table_name,
                    ccu.column_name AS foreign_column_name
                FROM information_schema.table_constraints AS tc
                JOIN information_schema.key_column_usage AS kcu
                    ON tc.constraint_name = kcu.constraint_name
                    AND tc.table_schema = kcu.table_schema
                JOIN information_schema.constraint_column_usage AS ccu
                    ON ccu.constraint_name = tc.constraint_name
                    AND ccu.table_schema = tc.table_schema
                WHERE tc.constraint_type = 'FOREIGN KEY'
                    AND tc.table_schema = 'public'
                ORDER BY tc.table_name
            """)
            foreign_keys = cur.fetchall()
        
        fk_count = len(foreign_keys)
        print(f"  Found {fk_count} foreign key constraints")
        
        for fk in foreign_keys:
            print(f"  {fk['table_name']}.{fk['column_name']} → {fk['foreign_table_name']}.{fk['foreign_column_name']}")
        
        print()
        
        # Summary
        print("=" * 60)
        if missing_tables:
            print("✗ Schema verification FAILED")
            print(f"  Missing tables: {', '.join(missing_tables)}")
            return False
        else:
            print("✓ Schema verification PASSED")
            print(f"  Tables: {len(tables)}")
            print(f"  Indexes: {index_count}")
            print(f"  Foreign Keys: {fk_count}")
            return True
        
    except Exception as e:
        print(f"✗ Error during verification: {e}")
        return False
    finally:
        close_db()


if __name__ == '__main__':
    success = verify_schema()
    sys.exit(0 if success else 1)
