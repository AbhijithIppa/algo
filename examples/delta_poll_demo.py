"""
Delta Poll Demo

This script demonstrates the delta polling functionality of the JIRA connector.
It shows how to:
1. Perform a one-time delta poll for a project
2. Start periodic polling in the background
3. Monitor polling progress

Usage:
    python examples/delta_poll_demo.py
"""

import asyncio
import logging
from datetime import datetime

from src.connector.config import load_config_from_env
from src.connector.delta_poll import DeltaPollService

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


async def demo_single_delta_poll():
    """Demonstrate a single delta poll operation."""
    logger.info("=== Single Delta Poll Demo ===")
    
    # Load configuration
    config = load_config_from_env()
    
    # Create delta poll service
    async with DeltaPollService(config) as service:
        # Perform delta poll for the first configured project
        project_key = config.projects[0]
        
        logger.info(f"Performing delta poll for project: {project_key}")
        stats = await service.delta_poll(project_key)
        
        # Display results
        logger.info("\n=== Delta Poll Results ===")
        logger.info(f"Total issues found: {stats['total_issues']}")
        logger.info(f"New issues: {stats['new_issues']}")
        logger.info(f"Updated issues: {stats['updated_issues']}")
        logger.info(f"Skipped issues: {stats['skipped_issues']}")
        logger.info(f"Pages processed: {stats['pages_processed']}")
        logger.info(f"Previous checkpoint: {stats['previous_checkpoint']}")
        logger.info(f"New checkpoint: {stats['new_checkpoint']}")
        
        if stats['errors']:
            logger.warning(f"Errors encountered: {len(stats['errors'])}")
            for error in stats['errors'][:5]:  # Show first 5 errors
                logger.warning(f"  - {error}")


async def demo_all_projects_delta_poll():
    """Demonstrate delta poll for all configured projects."""
    logger.info("=== All Projects Delta Poll Demo ===")
    
    # Load configuration
    config = load_config_from_env()
    
    # Create delta poll service
    async with DeltaPollService(config) as service:
        logger.info(f"Performing delta poll for projects: {config.projects}")
        stats = await service.delta_poll_all_projects()
        
        # Display overall results
        logger.info("\n=== Overall Results ===")
        logger.info(f"Total issues: {stats['total_issues']}")
        logger.info(f"New issues: {stats['total_new']}")
        logger.info(f"Updated issues: {stats['total_updated']}")
        logger.info(f"Skipped issues: {stats['total_skipped']}")
        logger.info(f"Total errors: {stats['total_errors']}")
        
        # Display per-project results
        logger.info("\n=== Per-Project Results ===")
        for project_key, project_stats in stats['projects'].items():
            if 'error' in project_stats:
                logger.error(f"{project_key}: {project_stats['error']}")
            else:
                logger.info(
                    f"{project_key}: "
                    f"{project_stats['total_issues']} issues "
                    f"(new: {project_stats['new_issues']}, "
                    f"updated: {project_stats['updated_issues']}, "
                    f"skipped: {project_stats['skipped_issues']})"
                )


async def demo_periodic_polling():
    """Demonstrate periodic polling with background task."""
    logger.info("=== Periodic Polling Demo ===")
    
    # Load configuration
    config = load_config_from_env()
    
    logger.info(
        f"Starting periodic polling with interval: "
        f"{config.poll_interval_minutes} minutes"
    )
    logger.info("Press Ctrl+C to stop...")
    
    # Create delta poll service
    service = DeltaPollService(config)
    
    try:
        # Start periodic polling as background task
        polling_task = service.start_periodic_polling_background()
        
        # Let it run for a while (or until interrupted)
        await polling_task
        
    except KeyboardInterrupt:
        logger.info("\nReceived interrupt signal, stopping...")
    finally:
        await service.stop_periodic_polling()
        await service.close()
        logger.info("Periodic polling stopped")


async def demo_manual_periodic_polling():
    """Demonstrate manual periodic polling with custom logic."""
    logger.info("=== Manual Periodic Polling Demo ===")
    
    # Load configuration
    config = load_config_from_env()
    
    # Override poll interval for demo (use 2 minutes instead of configured value)
    demo_interval_minutes = 2
    logger.info(f"Using demo interval: {demo_interval_minutes} minutes")
    
    # Create delta poll service
    async with DeltaPollService(config) as service:
        try:
            # Run 3 polling cycles
            for cycle in range(1, 4):
                logger.info(f"\n=== Polling Cycle {cycle} ===")
                logger.info(f"Time: {datetime.now()}")
                
                # Perform delta poll
                stats = await service.delta_poll_all_projects()
                
                logger.info(
                    f"Cycle {cycle} completed: "
                    f"{stats['total_issues']} issues processed "
                    f"(new: {stats['total_new']}, "
                    f"updated: {stats['total_updated']}, "
                    f"skipped: {stats['total_skipped']})"
                )
                
                # Wait before next cycle (unless it's the last cycle)
                if cycle < 3:
                    logger.info(f"Waiting {demo_interval_minutes} minutes...")
                    await asyncio.sleep(demo_interval_minutes * 60)
            
            logger.info("\n=== Demo completed ===")
            
        except KeyboardInterrupt:
            logger.info("\nReceived interrupt signal, stopping...")


async def main():
    """Main demo function."""
    print("\n" + "="*60)
    print("JIRA Delta Poll Demo")
    print("="*60 + "\n")
    
    print("Choose a demo:")
    print("1. Single project delta poll")
    print("2. All projects delta poll")
    print("3. Periodic polling (background task)")
    print("4. Manual periodic polling (3 cycles)")
    print()
    
    choice = input("Enter choice (1-4): ").strip()
    
    if choice == "1":
        await demo_single_delta_poll()
    elif choice == "2":
        await demo_all_projects_delta_poll()
    elif choice == "3":
        await demo_periodic_polling()
    elif choice == "4":
        await demo_manual_periodic_polling()
    else:
        print("Invalid choice")


if __name__ == "__main__":
    asyncio.run(main())
