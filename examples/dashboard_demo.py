"""
Dashboard Queries Demo.

This script demonstrates how to use the DashboardQueries class
to retrieve aggregated metrics for dashboard visualization.
"""

import logging
from datetime import datetime, timedelta

from src.storage.db import get_db
from src.dashboard.queries import DashboardQueries

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def main():
    """Run dashboard queries demo."""
    logger.info("Starting dashboard queries demo")
    
    # Initialize database connection
    db = get_db()
    
    # Create dashboard queries instance
    dashboard = DashboardQueries(
        db=db,
        query_timeout=30.0,
        cache_ttl=300  # 5 minutes
    )
    
    # Example 1: Get top-row metrics for all projects
    logger.info("\n=== Top-Row Metrics (All Projects) ===")
    try:
        top_row = dashboard.get_top_row_metrics(window_days=30)
        logger.info(f"Untriaged Count: {top_row['untriaged_count']}")
        logger.info(f"Avg Cycle Time: {top_row['avg_cycle_time_hours']:.2f} hours")
        logger.info(f"Blocked Hours/Week: {top_row['blocked_hours_per_week']:.2f}")
        logger.info(f"Reopen Rate: {top_row['reopen_rate_pct']:.2f}%")
    except Exception as e:
        logger.error(f"Error getting top-row metrics: {e}")
    
    # Example 2: Get top-row metrics for specific project
    logger.info("\n=== Top-Row Metrics (Project: DEMO) ===")
    try:
        top_row_project = dashboard.get_top_row_metrics(
            project='DEMO',
            window_days=30
        )
        logger.info(f"Untriaged Count: {top_row_project['untriaged_count']}")
        logger.info(f"Avg Cycle Time: {top_row_project['avg_cycle_time_hours']:.2f} hours")
    except Exception as e:
        logger.error(f"Error getting project metrics: {e}")
    
    # Example 3: Get per-assignee metrics
    logger.info("\n=== Per-Assignee Metrics ===")
    try:
        per_assignee = dashboard.get_per_assignee_metrics(
            project='DEMO',
            throughput_window_days=14,
            stalled_days_threshold=7
        )
        
        for assignee in per_assignee[:5]:  # Show top 5
            logger.info(
                f"{assignee['assignee_name']}: "
                f"Throughput={assignee['throughput']}, "
                f"Stalled={assignee['stalled_count']}"
            )
    except Exception as e:
        logger.error(f"Error getting per-assignee metrics: {e}")
    
    # Example 4: Get risk metrics
    logger.info("\n=== Risk Metrics ===")
    try:
        risk = dashboard.get_risk_metrics(
            project='DEMO',
            limit=10
        )
        
        logger.info(f"Blocked Issues Count: {risk['blocked_issues_count']}")
        logger.info(f"Longest Blocked Issues:")
        for issue in risk['longest_blocked'][:3]:  # Show top 3
            logger.info(
                f"  {issue['issue_id']}: {issue['summary']} "
                f"({issue['total_blocked_days']:.1f} days)"
            )
    except Exception as e:
        logger.error(f"Error getting risk metrics: {e}")
    
    # Example 5: Get sprint summary
    logger.info("\n=== Sprint Summary (Sprint ID: 1) ===")
    try:
        sprint_summary = dashboard.get_sprint_summary(
            sprint_id=1,
            project='DEMO'
        )
        
        sprint_info = sprint_summary['sprint_info']
        logger.info(f"Sprint: {sprint_info['name']}")
        logger.info(f"State: {sprint_info['state']}")
        logger.info(f"Total Issues: {sprint_summary['total_issues']}")
        logger.info(f"Status Breakdown: {sprint_summary['status_counts']}")
    except Exception as e:
        logger.error(f"Error getting sprint summary: {e}")
    
    # Example 6: Filter by sprint
    logger.info("\n=== Metrics Filtered by Sprint ===")
    try:
        sprint_metrics = dashboard.get_top_row_metrics(
            project='DEMO',
            sprint_id=1,
            window_days=30
        )
        logger.info(f"Sprint Avg Cycle Time: {sprint_metrics['avg_cycle_time_hours']:.2f} hours")
    except Exception as e:
        logger.error(f"Error getting sprint metrics: {e}")
    
    # Example 7: Filter by assignee
    logger.info("\n=== Metrics Filtered by Assignee ===")
    try:
        assignee_metrics = dashboard.get_top_row_metrics(
            project='DEMO',
            assignee_id='user123',
            window_days=30
        )
        logger.info(f"Assignee Avg Cycle Time: {assignee_metrics['avg_cycle_time_hours']:.2f} hours")
    except Exception as e:
        logger.error(f"Error getting assignee metrics: {e}")
    
    # Example 8: Cache demonstration
    logger.info("\n=== Cache Demonstration ===")
    try:
        # First call - hits database
        start = datetime.now()
        dashboard.get_top_row_metrics(project='DEMO')
        first_duration = (datetime.now() - start).total_seconds()
        logger.info(f"First call duration: {first_duration:.3f}s")
        
        # Second call - uses cache
        start = datetime.now()
        dashboard.get_top_row_metrics(project='DEMO')
        second_duration = (datetime.now() - start).total_seconds()
        logger.info(f"Second call duration (cached): {second_duration:.3f}s")
        
        # Clear cache
        dashboard.clear_cache()
        logger.info("Cache cleared")
    except Exception as e:
        logger.error(f"Error in cache demo: {e}")
    
    logger.info("\nDashboard queries demo completed")


if __name__ == '__main__':
    main()
