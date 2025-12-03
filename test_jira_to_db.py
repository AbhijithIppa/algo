#!/usr/bin/env python
"""
Test script to verify JIRA connectivity and database operations.

This script:
1. Tests JIRA authentication and connectivity
2. Fetches issues from configured JIRA projects
3. Tests database connectivity
4. Saves fetched issues to the database

Usage:
    python test_jira_to_db.py
"""

import asyncio
import logging
import json
from datetime import datetime
from typing import Dict, Any, List
from dotenv import load_dotenv

from src.connector import JiraClient, load_config_from_env
from src.storage.db import DatabaseConnection

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def print_section(title: str):
    """Print a formatted section header."""
    print(f"\n{'='*70}")
    print(f"  {title}")
    print(f"{'='*70}\n")


async def test_jira_connectivity(client: JiraClient) -> bool:
    """
    Test JIRA connectivity and authentication.
    
    Args:
        client: JiraClient instance
        
    Returns:
        True if connection is successful, False otherwise
    """
    print_section("Testing JIRA Connectivity")
    
    try:
        health = await client.health_check()
        
        if health.get('status') == 'healthy':
            logger.info("✓ JIRA connection successful!")
            logger.info(f"  - JIRA URL: {health.get('jira_url')}")
            logger.info(f"  - Authenticated as: {health.get('user')}")
            logger.info(f"  - Account ID: {health.get('account_id')}")
            return True
        else:
            logger.error("✗ JIRA connection failed!")
            logger.error(f"  - Error: {health.get('error')}")
            return False
            
    except Exception as e:
        logger.error(f"✗ JIRA connection error: {e}")
        return False


async def fetch_jira_issues(client: JiraClient, project: str, max_issues: int = 5) -> List[Dict[str, Any]]:
    """
    Fetch issues from JIRA.
    
    Args:
        client: JiraClient instance
        project: Project key
        max_issues: Maximum number of issues to fetch
        
    Returns:
        List of issue dictionaries
    """
    print_section(f"Fetching Issues from Project: {project}")
    
    try:
        # Search for recent issues
        jql = f"project = {project} ORDER BY updated DESC"
        logger.info(f"JQL Query: {jql}")
        
        results = await client.search_issues(
            jql=jql,
            start_at=0,
            max_results=max_issues
        )
        
        total = results.get('total', 0)
        issues = results.get('issues', [])
        
        logger.info(f"✓ Found {total} total issues in project {project}")
        logger.info(f"✓ Fetched {len(issues)} issues")
        
        # Display issue details
        if issues:
            print("\nIssue Details:")
            print("-" * 70)
            for i, issue in enumerate(issues, 1):
                key = issue.get('key')
                fields = issue.get('fields', {})
                summary = fields.get('summary', 'No summary')
                status = fields.get('status', {}).get('name', 'Unknown')
                issue_type = fields.get('issuetype', {}).get('name', 'Unknown')
                assignee = fields.get('assignee', {})
                assignee_name = assignee.get('displayName', 'Unassigned') if assignee else 'Unassigned'
                
                print(f"{i}. {key}: {summary}")
                print(f"   Type: {issue_type} | Status: {status} | Assignee: {assignee_name}")
                
                # Show changelog info
                changelog = issue.get('changelog', {})
                histories = changelog.get('histories', [])
                print(f"   Changelog entries: {len(histories)}")
                print()
        
        return issues
        
    except Exception as e:
        logger.error(f"✗ Error fetching issues: {e}")
        return []


def test_database_connectivity(db: DatabaseConnection) -> bool:
    """
    Test database connectivity.
    
    Args:
        db: DatabaseConnection instance
        
    Returns:
        True if connection is successful, False otherwise
    """
    print_section("Testing Database Connectivity")
    
    try:
        # Initialize connection pool
        db.initialize_pool()
        logger.info("✓ Database connection pool initialized")
        
        # Perform health check
        if db.health_check():
            logger.info("✓ Database health check passed")
            
            # Get database version
            result = db.execute_query("SELECT version()")
            if result:
                version = result[0].get('version', 'Unknown')
                logger.info(f"  - PostgreSQL version: {version[:50]}...")
            
            # Check if tables exist
            tables_query = """
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'public'
                ORDER BY table_name
            """
            tables = db.execute_query(tables_query)
            
            if tables:
                logger.info(f"✓ Found {len(tables)} tables in database:")
                for table in tables:
                    logger.info(f"  - {table['table_name']}")
            else:
                logger.warning("⚠ No tables found in database. Run migrations first!")
            
            return True
        else:
            logger.error("✗ Database health check failed")
            return False
            
    except Exception as e:
        logger.error(f"✗ Database connection error: {e}")
        return False


def save_issues_to_db(db: DatabaseConnection, issues: List[Dict[str, Any]]) -> int:
    """
    Save issues to the database.
    
    Args:
        db: DatabaseConnection instance
        issues: List of issue dictionaries from JIRA
        
    Returns:
        Number of issues saved
    """
    print_section("Saving Issues to Database")
    
    if not issues:
        logger.warning("No issues to save")
        return 0
    
    saved_count = 0
    
    try:
        for issue in issues:
            key = issue.get('key')
            fields = issue.get('fields', {})
            
            # Extract issue data
            issue_data = {
                'issue_id': key,
                'project': fields.get('project', {}).get('key', 'UNKNOWN'),
                'type': fields.get('issuetype', {}).get('name', 'Unknown'),
                'summary': fields.get('summary', ''),
                'description': fields.get('description', ''),
                'status': fields.get('status', {}).get('name', 'Unknown'),
                'created_at': fields.get('created'),
                'updated_at': fields.get('updated'),
                'reporter_id': fields.get('reporter', {}).get('accountId') if fields.get('reporter') else None,
                'reporter_name': fields.get('reporter', {}).get('displayName') if fields.get('reporter') else None,
                'assignee_id': fields.get('assignee', {}).get('accountId') if fields.get('assignee') else None,
                'assignee_name': fields.get('assignee', {}).get('displayName') if fields.get('assignee') else None,
                'priority': fields.get('priority', {}).get('name') if fields.get('priority') else None,
                'resolution': fields.get('resolution', {}).get('name') if fields.get('resolution') else None,
                'labels': fields.get('labels', []),
                'components': [c.get('name') for c in fields.get('components', [])],
                'raw_json': json.dumps(issue)
            }
            
            # Upsert issue
            upsert_query = """
                INSERT INTO issues (
                    issue_id, project, type, summary, description, status,
                    created_at, updated_at, reporter_id, reporter_name,
                    assignee_id, assignee_name, priority, resolution,
                    labels, components, raw_json
                ) VALUES (
                    %(issue_id)s, %(project)s, %(type)s, %(summary)s, %(description)s, %(status)s,
                    %(created_at)s, %(updated_at)s, %(reporter_id)s, %(reporter_name)s,
                    %(assignee_id)s, %(assignee_name)s, %(priority)s, %(resolution)s,
                    %(labels)s, %(components)s, %(raw_json)s::jsonb
                )
                ON CONFLICT (issue_id) DO UPDATE SET
                    type = EXCLUDED.type,
                    summary = EXCLUDED.summary,
                    description = EXCLUDED.description,
                    status = EXCLUDED.status,
                    updated_at = EXCLUDED.updated_at,
                    assignee_id = EXCLUDED.assignee_id,
                    assignee_name = EXCLUDED.assignee_name,
                    priority = EXCLUDED.priority,
                    resolution = EXCLUDED.resolution,
                    labels = EXCLUDED.labels,
                    components = EXCLUDED.components,
                    raw_json = EXCLUDED.raw_json
            """
            
            with db.get_cursor(commit=True) as cur:
                cur.execute(upsert_query, issue_data)
                saved_count += 1
                logger.info(f"✓ Saved issue: {key}")
        
        logger.info(f"\n✓ Successfully saved {saved_count} issues to database")
        return saved_count
        
    except Exception as e:
        logger.error(f"✗ Error saving issues to database: {e}")
        return saved_count


def verify_saved_issues(db: DatabaseConnection, project: str) -> None:
    """
    Verify issues were saved correctly.
    
    Args:
        db: DatabaseConnection instance
        project: Project key to verify
    """
    print_section("Verifying Saved Issues")
    
    try:
        # Count issues in database
        count_query = "SELECT COUNT(*) as count FROM issues WHERE project = %s"
        result = db.execute_query(count_query, (project,))
        count = result[0]['count'] if result else 0
        
        logger.info(f"✓ Found {count} issues for project {project} in database")
        
        # Get recent issues
        recent_query = """
            SELECT issue_id, summary, status, assignee_name, updated_at
            FROM issues
            WHERE project = %s
            ORDER BY updated_at DESC
            LIMIT 5
        """
        recent_issues = db.execute_query(recent_query, (project,))
        
        if recent_issues:
            print("\nRecent Issues in Database:")
            print("-" * 70)
            for issue in recent_issues:
                print(f"  {issue['issue_id']}: {issue['summary']}")
                print(f"    Status: {issue['status']} | Assignee: {issue['assignee_name'] or 'Unassigned'}")
                print(f"    Updated: {issue['updated_at']}")
                print()
        
    except Exception as e:
        logger.error(f"✗ Error verifying saved issues: {e}")


async def main():
    """Main test function."""
    print("\n" + "="*70)
    print("  JIRA to Database Integration Test")
    print("="*70)
    
    # Load environment variables
    load_dotenv()
    
    try:
        # Load JIRA configuration
        config = load_config_from_env()
        logger.info(f"Loaded configuration for JIRA: {config.jira_base_url}")
        logger.info(f"Projects: {', '.join(config.projects)}")
        
        # Test JIRA connectivity
        async with JiraClient(config) as client:
            jira_ok = await test_jira_connectivity(client)
            
            if not jira_ok:
                logger.error("JIRA connectivity test failed. Please check your configuration.")
                return
            
            # Fetch issues from first project
            project = config.projects[0]
            issues = await fetch_jira_issues(client, project, max_issues=5)
            
            if not issues:
                logger.warning("No issues fetched from JIRA")
                return
        
        # Test database connectivity
        db = DatabaseConnection()
        db_ok = test_database_connectivity(db)
        
        if not db_ok:
            logger.error("Database connectivity test failed. Please check your configuration.")
            db.close_pool()
            return
        
        # Save issues to database
        saved_count = save_issues_to_db(db, issues)
        
        if saved_count > 0:
            # Verify saved issues
            verify_saved_issues(db, project)
        
        # Cleanup
        db.close_pool()
        
        # Final summary
        print_section("Test Summary")
        logger.info(f"✓ JIRA Connectivity: {'PASSED' if jira_ok else 'FAILED'}")
        logger.info(f"✓ Database Connectivity: {'PASSED' if db_ok else 'FAILED'}")
        logger.info(f"✓ Issues Fetched: {len(issues)}")
        logger.info(f"✓ Issues Saved: {saved_count}")
        
        if jira_ok and db_ok and saved_count > 0:
            print("\n🎉 All tests passed! JIRA to Database integration is working.")
        else:
            print("\n⚠️  Some tests failed. Please check the logs above.")
        
    except Exception as e:
        logger.error(f"Test failed with error: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
