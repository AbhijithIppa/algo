"""
Demo script for JIRA backfill functionality.

This script demonstrates how to use the BackfillService to perform
initial bulk import of historical JIRA data.
"""

import asyncio
import logging
from src.connector.config import load_config_from_env
from src.connector.backfill import BackfillService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


async def main():
    """Run backfill demo."""
    try:
        # Load configuration from environment
        config = load_config_from_env()
        logger.info(f"Loaded configuration for projects: {config.projects}")
        
        # Create backfill service
        async with BackfillService(config) as backfill_service:
            
            # Option 1: Backfill a single project
            if len(config.projects) == 1:
                project_key = config.projects[0]
                logger.info(f"Starting backfill for single project: {project_key}")
                
                stats = await backfill_service.backfill_project(project_key)
                
                logger.info(f"\nBackfill Results for {project_key}:")
                logger.info(f"  Total issues found: {stats['total_issues']}")
                logger.info(f"  Issues processed: {stats['processed_issues']}")
                logger.info(f"  Pages processed: {stats['pages_processed']}")
                logger.info(f"  Latest checkpoint: {stats['latest_checkpoint']}")
                logger.info(f"  Errors: {len(stats['errors'])}")
                
                if stats['errors']:
                    logger.warning(f"\nErrors encountered:")
                    for error in stats['errors'][:5]:  # Show first 5 errors
                        logger.warning(f"  - {error}")
            
            # Option 2: Backfill all configured projects
            else:
                logger.info(f"Starting backfill for all projects: {config.projects}")
                
                overall_stats = await backfill_service.backfill_all_projects()
                
                logger.info(f"\nOverall Backfill Results:")
                logger.info(f"  Total issues: {overall_stats['total_issues']}")
                logger.info(f"  Total processed: {overall_stats['total_processed']}")
                logger.info(f"  Total errors: {overall_stats['total_errors']}")
                
                logger.info(f"\nPer-Project Results:")
                for project_key, project_stats in overall_stats['projects'].items():
                    if 'error' in project_stats:
                        logger.error(f"  {project_key}: {project_stats['error']}")
                    else:
                        logger.info(
                            f"  {project_key}: "
                            f"{project_stats['processed_issues']}/{project_stats['total_issues']} issues, "
                            f"{len(project_stats['errors'])} errors"
                        )
        
        logger.info("\nBackfill completed successfully!")
        
    except Exception as e:
        logger.error(f"Backfill failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())
