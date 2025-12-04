#!/usr/bin/env python3
"""
JIRA Analytics PoC - Interactive Demo Script

This script provides an interactive demonstration of the JIRA Analytics PoC system,
including backfill, webhook simulation, signal computation, and data verification.

Usage:
    python demo.py [--project PROJECT_KEY] [--skip-backfill] [--skip-signals]

Requirements:
    - Docker services running (PostgreSQL, OpenSearch, Metabase)
    - .env file configured with JIRA credentials
    - Database migrations applied
"""

import asyncio
import argparse
import logging
import sys
import os
from datetime import datetime, timedelta
from typing import Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def print_banner(text: str, char: str = "="):
    """Print a formatted banner."""
    width = 70
    print()
    print(char * width)
    print(f" {text}")
    print(char * width)
    print()


def print_section(text: str):
    """Print a section header."""
    print()
    print(f">>> {text}")
    print("-" * 70)


def print_success(text: str):
    """Print a success message."""
    print(f"✓ {text}")


def print_error(text: str):
    """Print an error message."""
    print(f"✗ {text}")


def print_info(text: str, indent: int = 2):
    """Print an info message."""
    print(f"{' ' * indent}{text}")


async def check_prerequisites():
    """Check that all prerequisites are met."""
    print_section("Checking Prerequisites")
    
    all_good = True
    
    # Check .env file
    if os.path.exists('.env'):
        print_success(".env file found")
    else:
        print_error(".env file not found")
        print_info("Please copy .env.example to .env and configure it")
        all_good = False
    
    # Check database connection
    try:
        from src.storage.db import get_db
        db = get_db()
        with db.get_cursor(commit=False) as cursor:
            cursor.execute("SELECT 1")
        print_success("Database connection successful")
    except Exception as e:
        print_error(f"Database connection failed: {e}")
        print_info("Please ensure PostgreSQL is running: docker-compose up -d postgres")
        all_good = False
    
    # Check if migrations are applied
    try:
        from src.storage.db import get_db
        db = get_db()
        with db.get_cursor(commit=False) as cursor:
            cursor.execute("""
                SELECT EXISTS (
                    SELECT FROM information_schema.tables 
                    WHERE table_name = 'issues'
                ) as table_exists
            """)
            result = cursor.fetchone()
            if result and result['table_exists']:
                print_success("Database migrations applied")
            else:
                print_error("Database migrations not applied")
                print_info("Please run: python -m src.storage.migrations migrate")
                all_good = False
    except Exception as e:
        print_error(f"Could not check migrations: {e}")
        all_good = False
    
    # Check configuration
    try:
        from src.connector.config import load_config_from_env
        config = load_config_from_env()
        print_success(f"Configuration loaded (Projects: {', '.join(config.projects)})")
    except Exception as e:
        print_error(f"Configuration error: {e}")
        print_info("Please check your .env file")
        all_good = False
    
    return all_good


async def demo_backfill(project_key: str):
    """Demonstrate backfill functionality."""
    print_banner("DEMO 1: Initial Backfill", "=")
    
    print("This demo will perform an initial backfill of historical JIRA data.")
    print(f"Target project: {project_key}")
    print()
    
    try:
        from src.connector.config import load_config_from_env
        from src.connector.backfill import BackfillService
        
        config = load_config_from_env()
        
        print_section("Starting Backfill")
        start_time = datetime.now()
        
        async with BackfillService(config) as backfill_service:
            stats = await backfill_service.backfill_project(project_key)
        
        duration = (datetime.now() - start_time).total_seconds()
        
        print_section("Backfill Results")
        print_success(f"Backfill completed in {duration:.2f} seconds")
        print_info(f"Total issues found: {stats['total_issues']}")
        print_info(f"Issues processed: {stats['processed_issues']}")
        print_info(f"Pages processed: {stats['pages_processed']}")
        print_info(f"Latest checkpoint: {stats['latest_checkpoint']}")
        print_info(f"Errors: {len(stats['errors'])}")
        
        if stats['errors']:
            print()
            print_info("First few errors:")
            for error in stats['errors'][:3]:
                print_info(f"  - {error}", indent=4)
        
        return stats
        
    except Exception as e:
        print_error(f"Backfill failed: {e}")
        logger.exception("Backfill error")
        return None


async def demo_signals(project_key: Optional[str] = None):
    """Demonstrate signal computation."""
    print_banner("DEMO 2: Signal Computation", "=")
    
    print("This demo will compute engineering signals from the ingested data.")
    print()
    
    try:
        from src.signals.engine import SignalsEngine
        from src.storage.db import get_db
        
        db = get_db()
        engine = SignalsEngine(db=db)
        
        print_section("Computing Signals")
        start_time = datetime.now()
        
        results = await engine.run_all(project_key=project_key)
        
        duration = (datetime.now() - start_time).total_seconds()
        
        print_section("Signal Computation Results")
        print_success(f"Signals computed in {duration:.2f} seconds")
        print()
        
        for signal_name, result in results.items():
            if result['status'] == 'success':
                print_success(f"{signal_name}")
                print_info(f"Signals computed: {result['count']}")
                if 'sample' in result:
                    print_info(f"Sample value: {result['sample']}")
            else:
                print_error(f"{signal_name}: {result.get('error', 'Unknown error')}")
        
        return results
        
    except Exception as e:
        print_error(f"Signal computation failed: {e}")
        logger.exception("Signal computation error")
        return None


async def demo_data_verification(project_key: str):
    """Verify data in the database."""
    print_banner("DEMO 3: Data Verification", "=")
    
    print("This demo will verify that data was correctly stored in the database.")
    print()
    
    try:
        from src.storage.db import get_db
        
        db = get_db()
        
        # Check issues
        print_section("Issues Table")
        with db.get_cursor(commit=False) as cursor:
            cursor.execute("""
                SELECT COUNT(*) as total_count, 
                       COUNT(DISTINCT project) as project_count,
                       COUNT(DISTINCT status) as status_count,
                       MIN(created_at) as min_created,
                       MAX(updated_at) as max_updated
                FROM issues
                WHERE project = %s
            """, (project_key,))
            
            row = cursor.fetchone()
            count, projects, statuses, min_created, max_updated = row['total_count'], row['project_count'], row['status_count'], row['min_created'], row['max_updated']
            
            print_info(f"Total issues: {count}")
            print_info(f"Unique projects: {projects}")
            print_info(f"Unique statuses: {statuses}")
            print_info(f"Oldest issue: {min_created}")
            print_info(f"Latest update: {max_updated}")
        
        # Check changelogs
        print_section("Changelogs Table")
        with db.get_cursor(commit=False) as cursor:
            cursor.execute("""
                SELECT COUNT(*) as total_count,
                       COUNT(DISTINCT field) as field_count,
                       MIN(at) as min_at,
                       MAX(at) as max_at
                FROM changelogs c
                JOIN issues i ON c.issue_id = i.issue_id
                WHERE i.project = %s
            """, (project_key,))
            
            row = cursor.fetchone()
            count, fields, min_at, max_at = row['total_count'], row['field_count'], row['min_at'], row['max_at']
            
            print_info(f"Total changelog entries: {count}")
            print_info(f"Unique fields changed: {fields}")
            print_info(f"Earliest change: {min_at}")
            print_info(f"Latest change: {max_at}")
        
        # Check comments
        print_section("Comments Table")
        with db.get_cursor(commit=False) as cursor:
            cursor.execute("""
                SELECT COUNT(*) as total_count
                FROM comments c
                JOIN issues i ON c.issue_id = i.issue_id
                WHERE i.project = %s
            """, (project_key,))
            
            count = cursor.fetchone()['total_count']
            print_info(f"Total comments: {count}")
        
        # Check signals
        print_section("Signals Table")
        with db.get_cursor(commit=False) as cursor:
            cursor.execute("""
                SELECT signal_name, COUNT(*) as count, AVG(value) as avg_value
                FROM signals s
                LEFT JOIN issues i ON s.issue_id = i.issue_id
                WHERE i.project = %s OR s.issue_id IS NULL
                GROUP BY signal_name
                ORDER BY signal_name
            """, (project_key,))
            
            rows = cursor.fetchall()
            
            if rows:
                for row in rows:
                    signal_name, count, avg_value = row['signal_name'], row['count'], row['avg_value']
                    avg_str = f"{avg_value:.2f}" if avg_value else "N/A"
                    print_info(f"{signal_name}: {count} records (avg: {avg_str})")
            else:
                print_info("No signals computed yet")
        
        # Sample issues
        print_section("Sample Issues")
        with db.get_cursor(commit=False) as cursor:
            cursor.execute("""
                SELECT issue_id, type, status, summary
                FROM issues
                WHERE project = %s
                ORDER BY updated_at DESC
                LIMIT 5
            """, (project_key,))
            
            rows = cursor.fetchall()
            
            for row in rows:
                issue_id, type_, status, summary = row['issue_id'], row['type'], row['status'], row['summary']
                print_info(f"{issue_id} [{type_}] {status}: {summary[:50]}...")
        
        print_success("Data verification complete")
        
    except Exception as e:
        print_error(f"Data verification failed: {e}")
        logger.exception("Verification error")


async def demo_webhook_instructions():
    """Display instructions for testing webhooks."""
    print_banner("DEMO 4: Webhook Testing", "=")
    
    print("To test webhook functionality, follow these steps:")
    print()
    
    print_section("Step 1: Start the API Server")
    print_info("In a separate terminal, run:")
    print_info("  python main.py", indent=4)
    print_info("or")
    print_info("  uvicorn src.api.app:app --reload", indent=4)
    print()
    
    print_section("Step 2: Configure JIRA Webhook")
    print_info("1. Go to your JIRA instance")
    print_info("2. Navigate to: Settings → System → Webhooks")
    print_info("3. Click 'Create a Webhook'")
    print_info("4. Configure:")
    print_info("   - Name: JIRA Analytics PoC", indent=6)
    print_info("   - URL: http://your-server:8000/webhook", indent=6)
    print_info("   - Events: jira:issue_created, jira:issue_updated,", indent=6)
    print_info("            comment_created, comment_updated", indent=6)
    print_info("   - Secret: (use the value from your .env WEBHOOK_SECRET)", indent=6)
    print()
    
    print_section("Step 3: Trigger Webhook Events")
    print_info("In JIRA, perform one of these actions:")
    print_info("  - Create a new issue")
    print_info("  - Update an existing issue (change status, assignee, etc.)")
    print_info("  - Add a comment to an issue")
    print()
    
    print_section("Step 4: Verify Webhook Receipt")
    print_info("Check the API server logs for webhook events")
    print_info("You should see log entries like:")
    print_info('  "Webhook event received: jira:issue_updated"', indent=4)
    print_info('  "Processing issue: PROJECT-123"', indent=4)
    print()
    
    print_section("Step 5: Verify Data in Database")
    print_info("Run this query to see the latest updates:")
    print_info("  psql -h localhost -U analytics_user -d jira_analytics", indent=4)
    print_info("  SELECT issue_id, status, updated_at", indent=4)
    print_info("  FROM issues", indent=4)
    print_info("  ORDER BY updated_at DESC", indent=4)
    print_info("  LIMIT 10;", indent=4)
    print()


async def demo_dashboard_access():
    """Display instructions for accessing the dashboard."""
    print_banner("DEMO 5: Dashboard Access", "=")
    
    print("The analytics dashboard is available through Metabase.")
    print()
    
    print_section("Accessing Metabase")
    print_info("1. Open your browser and navigate to:")
    print_info("   http://localhost:3000", indent=4)
    print()
    print_info("2. On first access, complete the setup:")
    print_info("   - Create an admin account", indent=4)
    print_info("   - Skip the 'Add your data' step (we'll do it manually)", indent=4)
    print()
    
    print_section("Connecting to the Database")
    print_info("1. Click 'Settings' (gear icon) → 'Admin' → 'Databases'")
    print_info("2. Click 'Add database'")
    print_info("3. Configure:")
    print_info("   - Database type: PostgreSQL", indent=4)
    print_info("   - Name: JIRA Analytics", indent=4)
    print_info("   - Host: postgres  ⚠️  IMPORTANT: Use 'postgres', NOT 'localhost'", indent=4)
    print_info("   - Port: 5432", indent=4)
    print_info("   - Database name: jira_analytics", indent=4)
    print_info("   - Username: analytics_user", indent=4)
    print_info("   - Password: analytics_pass", indent=4)
    print()
    print_info("⚠️  Common mistake: Using 'localhost' instead of 'postgres'")
    print_info("   Metabase runs in Docker, so it needs the Docker network hostname.")
    print()
    
    print_section("Creating Dashboard Queries")
    print_info("See docs/METABASE_SETUP.md for detailed instructions on creating:")
    print_info("  - Top-row metrics (untriaged count, avg cycle time, etc.)")
    print_info("  - Per-assignee metrics (throughput, stalled tickets)")
    print_info("  - Risk indicators (blocked issues, longest-blocked)")
    print()
    print_info("Or use the pre-built queries from metabase_queries.json")
    print()


async def demo_query_examples():
    """Display example SQL queries for exploring the data."""
    print_banner("DEMO 6: SQL Query Examples", "=")
    
    print("Here are some useful SQL queries to explore your JIRA analytics data.")
    print()
    
    print_section("Connect to Database")
    print_info("psql -h localhost -U analytics_user -d jira_analytics")
    print()
    
    queries = [
        ("View Recent Issues", """
SELECT issue_id, type, status, summary, updated_at
FROM issues
ORDER BY updated_at DESC
LIMIT 10;
"""),
        ("View Cycle Time Signals", """
SELECT i.issue_id, i.summary, s.value AS cycle_hours
FROM signals s
JOIN issues i ON s.issue_id = i.issue_id
WHERE s.signal_name = 'cycle_time'
ORDER BY s.value DESC
LIMIT 10;
"""),
        ("View Blocked Time by Issue", """
SELECT i.issue_id, i.summary, i.status, s.value AS blocked_hours
FROM signals s
JOIN issues i ON s.issue_id = i.issue_id
WHERE s.signal_name = 'blocked_time'
  AND s.value > 0
ORDER BY s.value DESC
LIMIT 10;
"""),
        ("View Stalled Tickets", """
SELECT i.issue_id, i.summary, i.status, i.assignee_name,
       EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled
FROM issues i
LEFT JOIN changelogs c ON i.issue_id = c.issue_id
WHERE i.resolution IS NULL
GROUP BY i.issue_id, i.summary, i.status, i.assignee_name
HAVING MAX(c.at) < NOW() - INTERVAL '7 days'
ORDER BY days_stalled DESC
LIMIT 10;
"""),
        ("View Assignee Throughput", """
SELECT assignee_name, COUNT(*) AS resolved_count
FROM issues i
JOIN changelogs c ON i.issue_id = c.issue_id
WHERE c.field = 'status'
  AND c.to_val IN ('Done', 'Resolved', 'Closed')
  AND c.at >= NOW() - INTERVAL '14 days'
GROUP BY assignee_name
ORDER BY resolved_count DESC;
"""),
        ("View Untriaged Backlog", """
SELECT issue_id, summary, status, priority,
       ARRAY_LENGTH(labels, 1) AS label_count
FROM issues
WHERE status = 'To Do'
  AND (priority IS NULL OR priority = '' OR ARRAY_LENGTH(labels, 1) IS NULL)
ORDER BY created_at DESC;
"""),
        ("View Status Transition History", """
SELECT c.issue_id, c.at, c.from_val, c.to_val, c.by_user_name
FROM changelogs c
WHERE c.field = 'status'
  AND c.issue_id = 'PROJECT-123'  -- Replace with your issue key
ORDER BY c.at;
"""),
    ]
    
    for title, query in queries:
        print_section(title)
        print(query)
    
    print_info("Tip: Save these queries in Metabase for easy access!")
    print()


async def main():
    """Main demo orchestration."""
    parser = argparse.ArgumentParser(
        description="JIRA Analytics PoC Interactive Demo"
    )
    parser.add_argument(
        "--project",
        type=str,
        help="JIRA project key to use for demo (default: first project in config)"
    )
    parser.add_argument(
        "--skip-backfill",
        action="store_true",
        help="Skip the backfill demo"
    )
    parser.add_argument(
        "--skip-signals",
        action="store_true",
        help="Skip the signal computation demo"
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run quick demo (skip backfill and signals)"
    )
    
    args = parser.parse_args()
    
    print_banner("JIRA Analytics PoC - Interactive Demo", "=")
    print("This script will guide you through the key features of the system.")
    print()
    
    # Check prerequisites
    if not await check_prerequisites():
        print()
        print_error("Prerequisites not met. Please fix the issues above and try again.")
        sys.exit(1)
    
    # Determine project key
    project_key = args.project
    if not project_key:
        from src.connector.config import load_config_from_env
        config = load_config_from_env()
        project_key = config.projects[0] if config.projects else None
    
    if not project_key:
        print_error("No project key specified and no projects in configuration")
        sys.exit(1)
    
    print_success(f"Using project: {project_key}")
    print()
    
    # Run demos
    try:
        # Demo 1: Backfill
        if not args.skip_backfill and not args.quick:
            await demo_backfill(project_key)
        
        # Demo 2: Signal Computation
        if not args.skip_signals and not args.quick:
            await demo_signals(project_key)
        
        # Demo 3: Data Verification
        await demo_data_verification(project_key)
        
        # Demo 4: Webhook Instructions
        await demo_webhook_instructions()
        
        # Demo 5: Dashboard Access
        await demo_dashboard_access()
        
        # Demo 6: Query Examples
        await demo_query_examples()
        
        # Final message
        print_banner("Demo Complete!", "=")
        print("You have successfully completed the JIRA Analytics PoC demo!")
        print()
        print("Next steps:")
        print_info("1. Start the API server: python main.py")
        print_info("2. Configure webhooks in JIRA")
        print_info("3. Access the dashboard at http://localhost:3000")
        print_info("4. Explore the data using the SQL queries above")
        print()
        print("For more information, see:")
        print_info("- README.md: General setup and usage")
        print_info("- docs/METABASE_SETUP.md: Dashboard configuration")
        print_info("- docs/API_ENDPOINTS.md: API documentation")
        print()
        
    except KeyboardInterrupt:
        print()
        print_info("Demo interrupted by user")
        sys.exit(0)
    except Exception as e:
        print()
        print_error(f"Demo failed: {e}")
        logger.exception("Demo error")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
