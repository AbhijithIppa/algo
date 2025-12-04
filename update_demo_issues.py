"""
Update Demo Issues to Generate Signal Data

This script updates your demo issues to create interesting signal data:
- Transitions issues through different statuses
- Adds time delays to simulate real work
- Creates conditions for various signals

Usage:
    python update_demo_issues.py
"""

import asyncio
import logging
from datetime import datetime, timedelta
import httpx
from src.connector import load_config_from_env

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def update_issues():
    """Update demo issues to create signal data."""
    
    config = load_config_from_env()
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        auth = (config.credentials.email, config.credentials.api_token)
        base_url = config.jira_base_url
        
        logger.info("="*60)
        logger.info("Updating Demo Issues for Signal Generation")
        logger.info("="*60)
        
        # Transition DEMO-3 to In Progress, then to Done (for cycle_time)
        logger.info("\n1. Transitioning DEMO-3: To Do → In Progress → Done")
        await transition_issue(client, base_url, auth, "DEMO-3", "In Progress")
        await asyncio.sleep(1)
        await transition_issue(client, base_url, auth, "DEMO-3", "Done")
        logger.info("   ✓ DEMO-3 completed (will generate cycle_time signal)")
        
        # Transition DEMO-4 to In Progress, then to Done
        logger.info("\n2. Transitioning DEMO-4: To Do → In Progress → Done")
        await transition_issue(client, base_url, auth, "DEMO-4", "In Progress")
        await asyncio.sleep(1)
        await transition_issue(client, base_url, auth, "DEMO-4", "Done")
        logger.info("   ✓ DEMO-4 completed (will generate cycle_time signal)")
        
        # Transition DEMO-5 to In Progress only (for stalled detection later)
        logger.info("\n3. Transitioning DEMO-5: To Do → In Progress")
        await transition_issue(client, base_url, auth, "DEMO-5", "In Progress")
        logger.info("   ✓ DEMO-5 in progress (will become stalled after 7 days)")
        
        # Transition DEMO-6 to Done (for assignee throughput)
        logger.info("\n4. Transitioning DEMO-6: To Do → In Progress → Done")
        await transition_issue(client, base_url, auth, "DEMO-6", "In Progress")
        await asyncio.sleep(1)
        await transition_issue(client, base_url, auth, "DEMO-6", "Done")
        logger.info("   ✓ DEMO-6 completed (will generate assignee throughput)")
        
        logger.info("\n" + "="*60)
        logger.info("Updates Complete!")
        logger.info("="*60)
        logger.info("\nNext steps:")
        logger.info("1. Run backfill to sync changes:")
        logger.info("   curl -X POST http://localhost:8000/backfill -H 'Content-Type: application/json' -d '{\"project\":\"DEMO\"}'")
        logger.info("\n2. Compute signals:")
        logger.info("   python compute_signals_demo.py")
        logger.info("\n3. Check the database for new signals!")
        logger.info("="*60)


async def transition_issue(client, base_url, auth, issue_key, target_status):
    """Transition an issue to a target status."""
    
    # Get available transitions
    response = await client.get(
        f"{base_url}/rest/api/3/issue/{issue_key}/transitions",
        auth=auth
    )
    response.raise_for_status()
    transitions = response.json()['transitions']
    
    # Find matching transition
    transition_id = None
    for t in transitions:
        if target_status.lower() in t['name'].lower() or t['to']['name'].lower() == target_status.lower():
            transition_id = t['id']
            break
    
    if not transition_id:
        logger.warning(f"   ⚠ Transition to '{target_status}' not available for {issue_key}")
        logger.info(f"   Available: {[t['name'] for t in transitions]}")
        return
    
    # Perform transition
    response = await client.post(
        f"{base_url}/rest/api/3/issue/{issue_key}/transitions",
        json={"transition": {"id": transition_id}},
        auth=auth
    )
    response.raise_for_status()
    logger.info(f"   → {issue_key} moved to {target_status}")


if __name__ == "__main__":
    asyncio.run(update_issues())
