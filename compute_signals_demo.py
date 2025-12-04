"""
Compute Signals for Demo Project

This script computes all available signals for your JIRA project.
Signals include:
- Stalled tickets (no updates for X days)
- Blocked time (time spent in blocked status)
- Cycle time (time from start to completion)
- Reopen rate (how often issues are reopened)
- Assignee throughput (issues completed per assignee)
- Untriaged backlog (issues without proper triage)

Usage:
    python compute_signals_demo.py
"""

import asyncio
import logging
from src.signals.engine import SignalsEngine
from src.storage.analytics_store import AnalyticsStore
from src.connector.config import load_config_from_env

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    """Compute signals for all configured projects."""
    
    try:
        # Load configuration
        config = load_config_from_env()
        logger.info(f"Loaded configuration for projects: {config.projects}")
        
        # Initialize analytics store
        store = AnalyticsStore()
        logger.info("Analytics store initialized")
        
        # Initialize signal engine
        engine = SignalsEngine(analytics_store=store)
        logger.info("Signal engine initialized")
        
        # Compute signals for each project
        for project in config.projects:
            logger.info(f"\n{'='*60}")
            logger.info(f"Computing signals for project: {project}")
            logger.info(f"{'='*60}\n")
            
            try:
                # Compute all signals
                results = await engine.run_all(project=project, persist=True)
                
                # Display results
                logger.info(f"\nSignal Computation Results for {project}:")
                logger.info(f"{'-'*60}")
                
                for signal_name, signal_result in results.get('signals', {}).items():
                    count = signal_result.get('count', 0)
                    logger.info(f"✓ {signal_name}: {count} signals computed")
                
                # Display errors if any
                if results.get('errors'):
                    logger.warning(f"\nErrors:")
                    for error_name, error_msg in results['errors'].items():
                        logger.warning(f"✗ {error_name}: {error_msg}")
                
                # Get summary statistics
                total_signals = results.get('total_signals_computed', 0)
                
                logger.info(f"\n{'-'*60}")
                logger.info(f"Total signals computed: {total_signals}")
                logger.info(f"{'-'*60}\n")
                
                # Display sample signals from results
                logger.info("\nSample Signals:")
                logger.info(f"{'-'*60}")
                
                # Show stalled tickets
                stalled_signals = results.get('signals', {}).get('stalled_tickets', {}).get('signals', [])
                if stalled_signals:
                    logger.info(f"\nStalled Tickets ({len(stalled_signals)}):")
                    for signal in stalled_signals[:5]:
                        logger.info(
                            f"  - {signal.issue_id}: "
                            f"{signal.value} days without update"
                        )
                
                # Show cycle time
                cycle_signals = results.get('signals', {}).get('cycle_time', {}).get('signals', [])
                if cycle_signals:
                    sorted_cycle = sorted(cycle_signals, key=lambda x: x.value, reverse=True)
                    logger.info(f"\nHigh Cycle Time Issues ({len(cycle_signals)}):")
                    for signal in sorted_cycle[:5]:
                        logger.info(
                            f"  - {signal.issue_id}: "
                            f"{signal.value:.1f} days"
                        )
                
                # Show blocked time
                blocked_signals = results.get('signals', {}).get('blocked_time', {}).get('signals', [])
                if blocked_signals:
                    logger.info(f"\nBlocked Issues ({len(blocked_signals)}):")
                    for signal in blocked_signals[:5]:
                        logger.info(
                            f"  - {signal.issue_id}: "
                            f"{signal.value:.1f} days blocked"
                        )
                
                # Show assignee throughput
                throughput_signals = results.get('signals', {}).get('assignee_throughput', {}).get('signals', [])
                if throughput_signals:
                    logger.info(f"\nAssignee Throughput:")
                    for signal in throughput_signals[:10]:
                        assignee = signal.metadata.get('assignee_name', 'Unknown')
                        logger.info(
                            f"  - {assignee}: "
                            f"{signal.value:.1f} issues/week"
                        )
                
            except Exception as e:
                logger.error(f"Error computing signals for {project}: {e}", exc_info=True)
                continue
        
        logger.info(f"\n{'='*60}")
        logger.info("Signal computation completed!")
        logger.info(f"{'='*60}\n")
        
    except Exception as e:
        logger.error(f"Failed to compute signals: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())
