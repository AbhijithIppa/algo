"""
Demo script showing how to use the JIRA connector authentication and configuration.

This script demonstrates:
1. Loading configuration from environment variables
2. Creating an authenticator
3. Performing a health check
4. Getting authentication headers
"""

import asyncio
import sys
import os

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.connector import load_config_from_env, JiraAuthenticator


async def main():
    """Main demo function."""
    print("=" * 60)
    print("JIRA Connector Authentication Demo")
    print("=" * 60)
    print()
    
    # Load configuration from environment
    try:
        print("Loading configuration from environment variables...")
        config = load_config_from_env()
        print(f"✓ Configuration loaded successfully")
        print(f"  - JIRA URL: {config.jira_base_url}")
        print(f"  - Auth Type: {config.auth_type}")
        print(f"  - Projects: {', '.join(config.projects)}")
        print(f"  - Poll Interval: {config.poll_interval_minutes} minutes")
        print(f"  - Batch Size: {config.batch_size}")
        print()
    except ValueError as e:
        print(f"✗ Configuration error: {e}")
        print()
        print("Please ensure the following environment variables are set:")
        print("  - JIRA_BASE_URL")
        print("  - JIRA_AUTH_TYPE (oauth2 or api_token)")
        print("  - JIRA_PROJECTS")
        print("  - WEBHOOK_SECRET")
        print("  - JIRA_CLIENT_ID and JIRA_CLIENT_SECRET (for OAuth2)")
        print("  - JIRA_API_TOKEN (for API token auth)")
        return
    
    # Create authenticator
    print("Creating authenticator...")
    authenticator = JiraAuthenticator(config)
    print("✓ Authenticator created")
    print()
    
    # Get authentication headers
    try:
        print("Getting authentication headers...")
        headers = await authenticator.get_auth_headers()
        print("✓ Authentication headers obtained")
        print(f"  - Authorization: {headers['Authorization'][:20]}...")
        print()
    except Exception as e:
        print(f"✗ Failed to get auth headers: {e}")
        print()
    
    # Perform health check
    print("Performing health check...")
    health = await authenticator.health_check()
    
    if health['status'] == 'healthy':
        print("✓ Health check passed")
        print(f"  - Status: {health['status']}")
        print(f"  - Authenticated: {health['authenticated']}")
        print(f"  - User: {health.get('user', 'N/A')}")
        print(f"  - Account ID: {health.get('account_id', 'N/A')}")
    else:
        print("✗ Health check failed")
        print(f"  - Status: {health['status']}")
        print(f"  - Error: {health.get('error', 'Unknown error')}")
    
    print()
    print("=" * 60)
    print("Demo completed")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
