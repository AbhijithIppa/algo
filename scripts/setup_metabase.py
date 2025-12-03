#!/usr/bin/env python3
"""
Metabase Setup Helper Script.

This script helps verify Metabase connectivity and provides
SQL queries for dashboard creation.

Requirements: 15.1, 15.2, 15.3, 15.4, 15.5
"""

import os
import sys
import time
import requests
from typing import Dict, Any, Optional
import json

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.storage.db import get_db


class MetabaseSetupHelper:
    """Helper class for Metabase setup and verification."""
    
    def __init__(
        self,
        metabase_url: str = "http://localhost:3000",
        db_host: str = "localhost",
        db_port: int = 5432,
        db_name: str = "jira_analytics",
        db_user: str = "analytics_user",
        db_password: str = "analytics_pass"
    ):
        """
        Initialize the setup helper.
        
        Args:
            metabase_url: Metabase URL
            db_host: PostgreSQL host
            db_port: PostgreSQL port
            db_name: Database name
            db_user: Database user
            db_password: Database password
        """
        self.metabase_url = metabase_url
        self.db_config = {
            'host': db_host,
            'port': db_port,
            'database': db_name,
            'user': db_user,
            'password': db_password
        }
    
    def check_metabase_health(self) -> bool:
        """
        Check if Metabase is running and healthy.
        
        Returns:
            True if healthy, False otherwise
        """
        try:
            response = requests.get(
                f"{self.metabase_url}/api/health",
                timeout=5
            )
            if response.status_code == 200:
                print("✓ Metabase is running and healthy")
                return True
            else:
                print(f"✗ Metabase health check failed: {response.status_code}")
                return False
        except requests.exceptions.RequestException as e:
            print(f"✗ Cannot connect to Metabase: {e}")
            return False
    
    def check_database_connection(self) -> bool:
        """
        Check if PostgreSQL database is accessible.
        
        Returns:
            True if accessible, False otherwise
        """
        try:
            db = get_db()
            result = db.execute_query("SELECT 1 AS test")
            if result and result[0]['test'] == 1:
                print("✓ PostgreSQL database is accessible")
                return True
            else:
                print("✗ PostgreSQL query failed")
                return False
        except Exception as e:
            print(f"✗ Cannot connect to PostgreSQL: {e}")
            return False
    
    def check_data_availability(self) -> Dict[str, int]:
        """
        Check what data is available in the database.
        
        Returns:
            Dictionary with table counts
        """
        db = get_db()
        counts = {}
        
        tables = [
            'issues',
            'changelogs',
            'comments',
            'sprints',
            'issue_sprint_history',
            'signals',
            'sync_checkpoints'
        ]
        
        print("\nData Availability:")
        print("-" * 50)
        
        for table in tables:
            try:
                result = db.execute_query(f"SELECT COUNT(*) as count FROM {table}")
                count = result[0]['count'] if result else 0
                counts[table] = count
                status = "✓" if count > 0 else "✗"
                print(f"{status} {table}: {count:,} records")
            except Exception as e:
                counts[table] = 0
                print(f"✗ {table}: Error - {e}")
        
        return counts
    
    def get_sample_projects(self) -> list:
        """
        Get list of projects in the database.
        
        Returns:
            List of project keys
        """
        try:
            db = get_db()
            result = db.execute_query(
                "SELECT DISTINCT project FROM issues ORDER BY project"
            )
            projects = [row['project'] for row in result]
            
            if projects:
                print("\nAvailable Projects:")
                print("-" * 50)
                for project in projects:
                    print(f"  • {project}")
            else:
                print("\n✗ No projects found in database")
            
            return projects
        except Exception as e:
            print(f"✗ Error fetching projects: {e}")
            return []
    
    def get_sample_sprints(self, limit: int = 5) -> list:
        """
        Get list of recent sprints.
        
        Args:
            limit: Maximum number of sprints to return
        
        Returns:
            List of sprint dictionaries
        """
        try:
            db = get_db()
            result = db.execute_query(
                """
                SELECT sprint_id, name, start_date, end_date
                FROM sprints
                ORDER BY start_date DESC
                LIMIT %s
                """,
                (limit,)
            )
            
            if result:
                print("\nRecent Sprints:")
                print("-" * 50)
                for sprint in result:
                    print(f"  • ID: {sprint['sprint_id']} - {sprint['name']}")
                    if sprint['start_date']:
                        print(f"    Start: {sprint['start_date']}")
                    if sprint['end_date']:
                        print(f"    End: {sprint['end_date']}")
            else:
                print("\n✗ No sprints found in database")
            
            return result
        except Exception as e:
            print(f"✗ Error fetching sprints: {e}")
            return []
    
    def print_connection_info(self):
        """Print database connection information for Metabase setup."""
        print("\nMetabase Database Connection Settings:")
        print("=" * 50)
        print(f"Database type: PostgreSQL")
        print(f"Name: JIRA Analytics")
        print(f"Host: {self.db_config['host']}")
        print(f"Port: {self.db_config['port']}")
        print(f"Database name: {self.db_config['database']}")
        print(f"Username: {self.db_config['user']}")
        print(f"Password: {self.db_config['password']}")
        print("=" * 50)
    
    def export_queries_to_file(self, output_file: str = "metabase_queries.json"):
        """
        Export all dashboard queries to a JSON file.
        
        Args:
            output_file: Output file path
        """
        queries = {
            "untriaged_count": {
                "name": "Untriaged Issue Count",
                "description": "Count of issues in To Do status missing priority, labels, or estimates",
                "sql": """
SELECT 
  COUNT(*) AS untriaged_count
FROM issues
WHERE status = 'To Do'
  AND (
    priority IS NULL 
    OR priority = '' 
    OR ARRAY_LENGTH(labels, 1) IS NULL
  )
  [[AND project = {{project}}]]
  [[AND assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = issues.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
                """.strip()
            },
            "avg_cycle_time": {
                "name": "Average Cycle Time (30 Days)",
                "description": "Average time from In Progress to Done in the last 30 days",
                "sql": """
WITH status_changes AS (
  SELECT 
    c.issue_id,
    MIN(CASE WHEN c.field = 'status' AND c.to_val = 'In Progress' THEN c.at END) AS started_at,
    MIN(CASE WHEN c.field = 'status' AND c.to_val IN ('Done', 'Resolved', 'Closed') THEN c.at END) AS done_at
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
  GROUP BY c.issue_id
)
SELECT 
  ROUND(AVG(EXTRACT(EPOCH FROM (done_at - started_at)) / 3600)::numeric, 2) AS avg_cycle_time_hours
FROM status_changes
WHERE started_at IS NOT NULL AND done_at IS NOT NULL
                """.strip()
            },
            "blocked_hours_per_week": {
                "name": "Blocked Hours Per Week",
                "description": "Average hours per week spent in Blocked status (last 30 days)",
                "sql": """
WITH status_periods AS (
  SELECT 
    c.issue_id,
    c.at AS start_time,
    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
    c.to_val AS status
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
)
SELECT 
  ROUND(
    (COALESCE(
      SUM(EXTRACT(EPOCH FROM (COALESCE(end_time, NOW()) - start_time)) / 3600),
      0
    ) / (30.0 / 7.0))::numeric,
    2
  ) AS blocked_hours_per_week
FROM status_periods
WHERE status = 'Blocked'
                """.strip()
            },
            "reopen_rate": {
                "name": "Reopen Rate",
                "description": "Percentage of resolved issues that were reopened (last 30 days)",
                "sql": """
WITH reopened AS (
  SELECT DISTINCT c.issue_id
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.from_val IN ('Done', 'Resolved', 'Closed')
    AND c.to_val NOT IN ('Done', 'Resolved', 'Closed')
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
),
resolved AS (
  SELECT DISTINCT c.issue_id
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.to_val IN ('Done', 'Resolved', 'Closed')
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
)
SELECT 
  ROUND(
    (COUNT(DISTINCT r.issue_id)::FLOAT / NULLIF(COUNT(DISTINCT res.issue_id), 0)) * 100,
    2
  ) AS reopen_rate_pct
FROM resolved res
LEFT JOIN reopened r ON res.issue_id = r.issue_id
                """.strip()
            },
            "assignee_throughput": {
                "name": "Assignee Throughput (14 Days)",
                "description": "Number of issues resolved per assignee in the last 14 days",
                "sql": """
SELECT 
  i.assignee_id,
  i.assignee_name,
  COUNT(*) AS resolved_count
FROM issues i
INNER JOIN changelogs c ON i.issue_id = c.issue_id
WHERE c.field = 'status'
  AND c.to_val IN ('Done', 'Resolved', 'Closed')
  AND c.at >= NOW() - INTERVAL '14 days'
  [[AND i.project = {{project}}]]
  [[AND i.assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = i.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
GROUP BY i.assignee_id, i.assignee_name
ORDER BY resolved_count DESC
                """.strip()
            },
            "stalled_tickets": {
                "name": "Stalled Tickets by Assignee",
                "description": "Count of unresolved issues with no updates for 7+ days, by assignee",
                "sql": """
SELECT 
  i.assignee_id,
  i.assignee_name,
  COUNT(DISTINCT i.issue_id) AS stalled_count
FROM issues i
LEFT JOIN changelogs c ON i.issue_id = c.issue_id
WHERE i.resolution IS NULL
  [[AND i.project = {{project}}]]
  [[AND i.assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = i.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
GROUP BY i.issue_id, i.assignee_id, i.assignee_name
HAVING COALESCE(MAX(c.at), i.created_at) < NOW() - INTERVAL '7 days'
                """.strip()
            },
            "blocked_issues": {
                "name": "Currently Blocked Issues",
                "description": "Issues currently in Blocked status",
                "sql": """
SELECT 
  i.issue_id,
  i.summary,
  i.assignee_name,
  i.priority,
  i.updated_at,
  EXTRACT(DAY FROM (NOW() - i.updated_at))::integer AS days_blocked
FROM issues i
WHERE i.status = 'Blocked'
  [[AND i.project = {{project}}]]
  [[AND i.assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = i.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
ORDER BY i.updated_at ASC
                """.strip()
            },
            "longest_blocked": {
                "name": "Top 10 Longest-Blocked Issues",
                "description": "Issues with the most total time spent in Blocked status",
                "sql": """
WITH status_periods AS (
  SELECT 
    c.issue_id,
    c.at AS start_time,
    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
    c.to_val AS status
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
),
blocked_times AS (
  SELECT 
    issue_id,
    SUM(EXTRACT(EPOCH FROM (COALESCE(end_time, NOW()) - start_time)) / 3600) AS total_blocked_hours
  FROM status_periods
  WHERE status = 'Blocked'
  GROUP BY issue_id
)
SELECT 
  i.issue_id,
  i.summary,
  i.status,
  i.assignee_name,
  i.priority,
  ROUND(bt.total_blocked_hours::numeric, 2) AS total_blocked_hours,
  ROUND((bt.total_blocked_hours / 24.0)::numeric, 1) AS total_blocked_days
FROM blocked_times bt
INNER JOIN issues i ON bt.issue_id = i.issue_id
ORDER BY bt.total_blocked_hours DESC
LIMIT 10
                """.strip()
            }
        }
        
        try:
            with open(output_file, 'w') as f:
                json.dump(queries, f, indent=2)
            print(f"\n✓ Queries exported to {output_file}")
        except Exception as e:
            print(f"\n✗ Error exporting queries: {e}")
    
    def run_full_check(self):
        """Run all checks and print summary."""
        print("=" * 50)
        print("Metabase Setup Verification")
        print("=" * 50)
        print()
        
        # Check Metabase
        metabase_ok = self.check_metabase_health()
        print()
        
        # Check database
        db_ok = self.check_database_connection()
        print()
        
        # Check data
        counts = self.check_data_availability()
        print()
        
        # Get projects
        projects = self.get_sample_projects()
        print()
        
        # Get sprints
        sprints = self.get_sample_sprints()
        print()
        
        # Print connection info
        self.print_connection_info()
        print()
        
        # Export queries
        self.export_queries_to_file()
        print()
        
        # Summary
        print("=" * 50)
        print("Summary")
        print("=" * 50)
        
        if metabase_ok and db_ok:
            print("✓ All systems operational")
            print()
            print("Next steps:")
            print("1. Open Metabase at http://localhost:3000")
            print("2. Follow the setup guide in docs/METABASE_SETUP.md")
            print("3. Use the queries in metabase_queries.json")
        else:
            print("✗ Some systems are not ready")
            print()
            if not metabase_ok:
                print("- Start Metabase: docker-compose up -d metabase")
            if not db_ok:
                print("- Start PostgreSQL: docker-compose up -d postgres")
        
        print()


def main():
    """Main entry point."""
    # Get configuration from environment
    metabase_url = os.getenv('METABASE_URL', 'http://localhost:3000')
    db_host = os.getenv('DB_HOST', 'localhost')
    db_port = int(os.getenv('DB_PORT', '5432'))
    db_name = os.getenv('DB_NAME', 'jira_analytics')
    db_user = os.getenv('DB_USER', 'analytics_user')
    db_password = os.getenv('DB_PASSWORD', 'analytics_pass')
    
    # Create helper
    helper = MetabaseSetupHelper(
        metabase_url=metabase_url,
        db_host=db_host,
        db_port=db_port,
        db_name=db_name,
        db_user=db_user,
        db_password=db_password
    )
    
    # Run checks
    helper.run_full_check()


if __name__ == '__main__':
    main()
