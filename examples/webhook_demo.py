"""
Webhook Handler Demo

This script demonstrates how to use the webhook handler to process
JIRA webhook events.
"""

import asyncio
import json
import hmac
import hashlib
from datetime import datetime

from src.connector.config import load_config_from_env
from src.connector.client import JiraClient
from src.connector.webhook import WebhookHandler
from src.storage.analytics_store import AnalyticsStore
from src.storage.db import get_db


async def demo_webhook_processing():
    """Demonstrate webhook event processing."""
    
    print("=" * 60)
    print("JIRA Webhook Handler Demo")
    print("=" * 60)
    print()
    
    # Load configuration
    print("Loading configuration...")
    config = load_config_from_env()
    print(f"✓ Configuration loaded for: {config.jira_base_url}")
    print()
    
    # Initialize components
    print("Initializing components...")
    db = get_db()
    analytics_store = AnalyticsStore(db=db)
    jira_client = JiraClient(config)
    webhook_handler = WebhookHandler(
        config=config,
        jira_client=jira_client,
        analytics_store=analytics_store
    )
    print("✓ Components initialized")
    print()
    
    # Example webhook payload (issue_updated event)
    webhook_payload = {
        "webhookEvent": "jira:issue_updated",
        "timestamp": datetime.now().isoformat(),
        "issue": {
            "key": "DEMO-123",
            "fields": {
                "project": {"key": "DEMO"},
                "issuetype": {"name": "Story"},
                "summary": "Demo webhook issue",
                "description": "This is a demo issue for webhook testing",
                "status": {"name": "In Progress"},
                "created": "2024-01-01T10:00:00Z",
                "updated": datetime.now().isoformat(),
                "reporter": {
                    "accountId": "user123",
                    "displayName": "Demo User",
                    "emailAddress": "demo@example.com"
                },
                "assignee": {
                    "accountId": "user456",
                    "displayName": "Assignee User",
                    "emailAddress": "assignee@example.com"
                },
                "labels": ["demo", "webhook"],
                "components": [{"name": "Backend"}],
                "priority": {"name": "High"},
                "resolution": None
            }
        },
        "changelog": {
            "histories": [
                {
                    "created": datetime.now().isoformat(),
                    "author": {
                        "accountId": "user456",
                        "displayName": "Assignee User"
                    },
                    "items": [
                        {
                            "field": "status",
                            "fromString": "To Do",
                            "toString": "In Progress"
                        }
                    ]
                }
            ]
        }
    }
    
    print("Example Webhook Payload:")
    print(json.dumps(webhook_payload, indent=2))
    print()
    
    # Compute signature
    payload_bytes = json.dumps(webhook_payload).encode('utf-8')
    signature = hmac.new(
        key=config.webhook_secret.encode('utf-8'),
        msg=payload_bytes,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    print(f"Computed Signature: {signature[:20]}...")
    print()
    
    # Process webhook event
    print("Processing webhook event...")
    try:
        result = await webhook_handler.process_webhook_event(
            payload=webhook_payload,
            signature=signature,
            raw_payload=payload_bytes
        )
        
        print("✓ Webhook processed successfully!")
        print()
        print("Result:")
        print(json.dumps(result, indent=2))
        print()
        
        # Verify data was stored
        if result['status'] == 'success':
            issue_key = result['issue_key']
            stored_issue = analytics_store.get_issue(issue_key)
            
            if stored_issue:
                print(f"✓ Issue {issue_key} stored in database")
                print(f"  - Project: {stored_issue['project']}")
                print(f"  - Status: {stored_issue['status']}")
                print(f"  - Summary: {stored_issue['summary']}")
            else:
                print(f"⚠ Issue {issue_key} not found in database")
        
    except Exception as e:
        print(f"✗ Error processing webhook: {e}")
    
    finally:
        # Cleanup
        await jira_client.close()
    
    print()
    print("=" * 60)
    print("Demo Complete")
    print("=" * 60)


async def demo_signature_validation():
    """Demonstrate webhook signature validation."""
    
    print("\n" + "=" * 60)
    print("Webhook Signature Validation Demo")
    print("=" * 60)
    print()
    
    # Load configuration
    config = load_config_from_env()
    db = get_db()
    analytics_store = AnalyticsStore(db=db)
    jira_client = JiraClient(config)
    webhook_handler = WebhookHandler(
        config=config,
        jira_client=jira_client,
        analytics_store=analytics_store
    )
    
    # Test payload
    payload = b'{"webhookEvent": "jira:issue_updated", "issue": {"key": "TEST-123"}}'
    
    # Valid signature
    valid_signature = hmac.new(
        key=config.webhook_secret.encode('utf-8'),
        msg=payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    print("Test 1: Valid Signature")
    print(f"Payload: {payload.decode('utf-8')}")
    print(f"Signature: {valid_signature[:20]}...")
    is_valid = webhook_handler.validate_signature(payload, valid_signature)
    print(f"Result: {'✓ Valid' if is_valid else '✗ Invalid'}")
    print()
    
    # Invalid signature
    invalid_signature = "invalid_signature_12345"
    
    print("Test 2: Invalid Signature")
    print(f"Payload: {payload.decode('utf-8')}")
    print(f"Signature: {invalid_signature}")
    is_valid = webhook_handler.validate_signature(payload, invalid_signature)
    print(f"Result: {'✓ Valid' if is_valid else '✗ Invalid (Expected)'}")
    print()
    
    # Wrong secret
    wrong_signature = hmac.new(
        key=b"wrong_secret",
        msg=payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    print("Test 3: Wrong Secret")
    print(f"Payload: {payload.decode('utf-8')}")
    print(f"Signature: {wrong_signature[:20]}...")
    is_valid = webhook_handler.validate_signature(payload, wrong_signature)
    print(f"Result: {'✓ Valid' if is_valid else '✗ Invalid (Expected)'}")
    
    await jira_client.close()
    
    print()
    print("=" * 60)


async def demo_supported_events():
    """Demonstrate supported webhook events."""
    
    print("\n" + "=" * 60)
    print("Supported Webhook Events")
    print("=" * 60)
    print()
    
    config = load_config_from_env()
    db = get_db()
    analytics_store = AnalyticsStore(db=db)
    jira_client = JiraClient(config)
    webhook_handler = WebhookHandler(
        config=config,
        jira_client=jira_client,
        analytics_store=analytics_store
    )
    
    events = webhook_handler.get_supported_events()
    
    print("The webhook handler supports the following event types:")
    print()
    for i, event in enumerate(events, 1):
        print(f"{i}. {event}")
    
    await jira_client.close()
    
    print()
    print("=" * 60)


async def main():
    """Run all demos."""
    
    try:
        # Demo 1: Supported events
        await demo_supported_events()
        
        # Demo 2: Signature validation
        await demo_signature_validation()
        
        # Demo 3: Full webhook processing
        # Note: This requires a valid database connection
        # await demo_webhook_processing()
        
        print("\n✓ All demos completed successfully!")
        
    except Exception as e:
        print(f"\n✗ Demo failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
