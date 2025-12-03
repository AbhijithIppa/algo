"""
Demo script for JIRA API Client.

This script demonstrates how to use the JiraClient to fetch issues
and search with JQL queries.

Usage:
    python examples/client_demo.py
"""

import asyncio
import logging
from src.connector import JiraClient, load_config_from_env

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


async def demo_fetch_issue(client: JiraClient, issue_key: str):
    """
    Demo: Fetch a single issue with changelog.
    
    Args:
        client: JiraClient instance
        issue_key: Issue key to fetch (e.g., "PROJ-123")
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Fetching issue: {issue_key}")
    logger.info(f"{'='*60}")
    
    try:
        issue = await client.fetch_issue(issue_key)
        
        # Display issue details
        fields = issue.get('fields', {})
        logger.info(f"Issue Key: {issue.get('key')}")
        logger.info(f"Summary: {fields.get('summary')}")
        logger.info(f"Status: {fields.get('status', {}).get('name')}")
        logger.info(f"Type: {fields.get('issuetype', {}).get('name')}")
        logger.info(f"Priority: {fields.get('priority', {}).get('name')}")
        logger.info(f"Assignee: {fields.get('assignee', {}).get('displayName', 'Unassigned')}")
        
        # Display changelog info
        changelog = issue.get('changelog', {})
        histories = changelog.get('histories', [])
        logger.info(f"Changelog entries: {len(histories)}")
        
        if histories:
            logger.info("\nRecent changes:")
            for history in histories[:3]:  # Show first 3 changes
                created = history.get('created', 'Unknown')
                author = history.get('author', {}).get('displayName', 'Unknown')
                items = history.get('items', [])
                logger.info(f"  - {created} by {author}")
                for item in items:
                    field = item.get('field')
                    from_val = item.get('fromString', 'None')
                    to_val = item.get('toString', 'None')
                    logger.info(f"    {field}: {from_val} → {to_val}")
        
    except Exception as e:
        logger.error(f"Error fetching issue: {e}")


async def demo_search_issues(client: JiraClient, jql: str, max_results: int = 10):
    """
    Demo: Search for issues using JQL.
    
    Args:
        client: JiraClient instance
        jql: JQL query string
        max_results: Maximum number of results to fetch
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Searching with JQL: {jql}")
    logger.info(f"{'='*60}")
    
    try:
        results = await client.search_issues(
            jql=jql,
            start_at=0,
            max_results=max_results
        )
        
        total = results.get('total', 0)
        issues = results.get('issues', [])
        
        logger.info(f"Total matching issues: {total}")
        logger.info(f"Returned in this page: {len(issues)}")
        
        if issues:
            logger.info("\nIssues:")
            for issue in issues:
                key = issue.get('key')
                fields = issue.get('fields', {})
                summary = fields.get('summary', 'No summary')
                status = fields.get('status', {}).get('name', 'Unknown')
                logger.info(f"  - {key}: {summary} [{status}]")
        
    except Exception as e:
        logger.error(f"Error searching issues: {e}")


async def demo_pagination(client: JiraClient, jql: str, page_size: int = 5):
    """
    Demo: Paginate through search results.
    
    Args:
        client: JiraClient instance
        jql: JQL query string
        page_size: Number of results per page
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Pagination demo with JQL: {jql}")
    logger.info(f"{'='*60}")
    
    try:
        start_at = 0
        page_num = 1
        total_fetched = 0
        
        while True:
            logger.info(f"\nFetching page {page_num} (startAt={start_at})...")
            
            results = await client.search_issues(
                jql=jql,
                start_at=start_at,
                max_results=page_size
            )
            
            total = results.get('total', 0)
            issues = results.get('issues', [])
            
            if not issues:
                logger.info("No more issues to fetch")
                break
            
            total_fetched += len(issues)
            logger.info(f"Fetched {len(issues)} issues (total so far: {total_fetched}/{total})")
            
            for issue in issues:
                key = issue.get('key')
                summary = issue.get('fields', {}).get('summary', 'No summary')
                logger.info(f"  - {key}: {summary}")
            
            # Move to next page
            start_at += page_size
            page_num += 1
            
            # Stop after 3 pages for demo purposes
            if page_num > 3:
                logger.info(f"\nStopping after 3 pages (fetched {total_fetched} of {total} total)")
                break
        
    except Exception as e:
        logger.error(f"Error during pagination: {e}")


async def main():
    """Main demo function."""
    logger.info("JIRA Client Demo")
    logger.info("=" * 60)
    
    try:
        # Load configuration from environment
        config = load_config_from_env()
        logger.info(f"Loaded config for JIRA: {config.jira_base_url}")
        logger.info(f"Projects: {', '.join(config.projects)}")
        
        # Create client
        async with JiraClient(config) as client:
            # Health check
            logger.info("\nPerforming health check...")
            health = await client.health_check()
            logger.info(f"Health status: {health.get('status')}")
            if health.get('authenticated'):
                logger.info(f"Authenticated as: {health.get('user')}")
            
            # Demo 1: Fetch a single issue
            # Replace with an actual issue key from your JIRA instance
            issue_key = f"{config.projects[0]}-1"
            await demo_fetch_issue(client, issue_key)
            
            # Demo 2: Search issues
            project = config.projects[0]
            jql = f"project = {project} ORDER BY created DESC"
            await demo_search_issues(client, jql, max_results=5)
            
            # Demo 3: Pagination
            jql = f"project = {project} AND status = 'In Progress'"
            await demo_pagination(client, jql, page_size=3)
        
        logger.info("\n" + "=" * 60)
        logger.info("Demo completed successfully!")
        
    except Exception as e:
        logger.error(f"Demo failed: {e}", exc_info=True)


if __name__ == "__main__":
    asyncio.run(main())
