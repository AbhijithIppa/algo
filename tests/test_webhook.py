"""
Tests for webhook handler.

This module tests the webhook event handling functionality including
signature validation, event parsing, enrichment, and data storage.
"""

import pytest
import hmac
import hashlib
import json
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch

from src.connector.webhook import WebhookHandler, WebhookSignatureError, SUPPORTED_EVENT_TYPES
from src.connector.config import ConnectorConfig, Credentials
from src.normalizer.models import NormalizedIssue, User


@pytest.fixture
def mock_config():
    """Create a mock connector configuration."""
    return ConnectorConfig(
        jira_base_url="https://test.atlassian.net",
        auth_type="api_token",
        credentials=Credentials(
            api_token="test_token",
            email="test@example.com"
        ),
        projects=["TEST"],
        webhook_secret="test_secret_key",
        poll_interval_minutes=15,
        batch_size=100,
        max_retries=3,
        request_timeout_seconds=30
    )


@pytest.fixture
def mock_jira_client():
    """Create a mock JIRA client."""
    client = Mock()
    client.fetch_issue = AsyncMock()
    return client


@pytest.fixture
def mock_analytics_store():
    """Create a mock analytics store."""
    store = Mock()
    store.store_normalized_issue = Mock()
    return store


@pytest.fixture
def webhook_handler(mock_config, mock_jira_client, mock_analytics_store):
    """Create a webhook handler instance."""
    return WebhookHandler(
        config=mock_config,
        jira_client=mock_jira_client,
        analytics_store=mock_analytics_store
    )


def test_validate_signature_valid(webhook_handler):
    """Test webhook signature validation with valid signature."""
    payload = b'{"test": "data"}'
    
    # Compute valid signature
    signature = hmac.new(
        key=b"test_secret_key",
        msg=payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    assert webhook_handler.validate_signature(payload, signature) is True


def test_validate_signature_invalid(webhook_handler):
    """Test webhook signature validation with invalid signature."""
    payload = b'{"test": "data"}'
    invalid_signature = "invalid_signature_12345"
    
    assert webhook_handler.validate_signature(payload, invalid_signature) is False


def test_validate_signature_wrong_secret(webhook_handler):
    """Test webhook signature validation with wrong secret."""
    payload = b'{"test": "data"}'
    
    # Compute signature with wrong secret
    signature = hmac.new(
        key=b"wrong_secret",
        msg=payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    assert webhook_handler.validate_signature(payload, signature) is False


def test_parse_event_payload_issue_created(webhook_handler):
    """Test parsing issue_created webhook event."""
    payload = {
        "webhookEvent": "jira:issue_created",
        "timestamp": "2024-01-01T12:00:00Z",
        "issue": {
            "key": "TEST-123",
            "fields": {
                "summary": "Test issue"
            }
        },
        "changelog": {
            "histories": []
        }
    }
    
    event = webhook_handler.parse_event_payload(payload)
    
    assert event is not None
    assert event['event_type'] == 'jira:issue_created'
    assert event['issue_key'] == 'TEST-123'
    assert event['has_changelog'] is True
    assert event['issue_data'] == payload['issue']


def test_parse_event_payload_issue_updated(webhook_handler):
    """Test parsing issue_updated webhook event."""
    payload = {
        "webhookEvent": "jira:issue_updated",
        "timestamp": "2024-01-01T12:00:00Z",
        "issue": {
            "key": "TEST-456",
            "fields": {
                "summary": "Updated issue"
            }
        }
    }
    
    event = webhook_handler.parse_event_payload(payload)
    
    assert event is not None
    assert event['event_type'] == 'jira:issue_updated'
    assert event['issue_key'] == 'TEST-456'
    assert event['has_changelog'] is False


def test_parse_event_payload_comment_created(webhook_handler):
    """Test parsing comment_created webhook event."""
    payload = {
        "webhookEvent": "comment_created",
        "timestamp": "2024-01-01T12:00:00Z",
        "comment": {
            "id": "10001",
            "body": "Test comment",
            "issue": {
                "key": "TEST-789",
                "fields": {
                    "summary": "Issue with comment"
                }
            }
        }
    }
    
    event = webhook_handler.parse_event_payload(payload)
    
    assert event is not None
    assert event['event_type'] == 'comment_created'
    assert event['issue_key'] == 'TEST-789'
    assert event['has_changelog'] is False


def test_parse_event_payload_unsupported_event(webhook_handler):
    """Test parsing unsupported webhook event type."""
    payload = {
        "webhookEvent": "unsupported:event_type",
        "timestamp": "2024-01-01T12:00:00Z"
    }
    
    event = webhook_handler.parse_event_payload(payload)
    
    assert event is None


def test_parse_event_payload_missing_issue(webhook_handler):
    """Test parsing webhook event with missing issue data."""
    payload = {
        "webhookEvent": "jira:issue_updated",
        "timestamp": "2024-01-01T12:00:00Z"
    }
    
    event = webhook_handler.parse_event_payload(payload)
    
    assert event is None


@pytest.mark.asyncio
async def test_enrich_event_with_changelog(webhook_handler, mock_jira_client):
    """Test enriching event that already has changelog."""
    event = {
        'event_type': 'jira:issue_created',
        'issue_key': 'TEST-123',
        'has_changelog': True,
        'issue_data': {'key': 'TEST-123'},
        'changelog_data': {'histories': []}
    }
    
    enriched = await webhook_handler.enrich_event(event)
    
    # Should not call API if changelog already present
    mock_jira_client.fetch_issue.assert_not_called()
    assert enriched == event


@pytest.mark.asyncio
async def test_enrich_event_without_changelog(webhook_handler, mock_jira_client):
    """Test enriching event missing changelog."""
    event = {
        'event_type': 'comment_created',
        'issue_key': 'TEST-456',
        'has_changelog': False,
        'issue_data': {'key': 'TEST-456'},
        'changelog_data': None
    }
    
    # Mock API response
    full_issue = {
        'key': 'TEST-456',
        'fields': {'summary': 'Test'},
        'changelog': {
            'histories': [
                {
                    'created': '2024-01-01T12:00:00Z',
                    'items': []
                }
            ]
        }
    }
    mock_jira_client.fetch_issue.return_value = full_issue
    
    enriched = await webhook_handler.enrich_event(event)
    
    # Should call API to fetch changelog
    mock_jira_client.fetch_issue.assert_called_once_with(
        issue_key='TEST-456',
        expand=['changelog']
    )
    assert enriched['has_changelog'] is True
    assert enriched['issue_data'] == full_issue
    assert enriched['changelog_data'] == full_issue['changelog']


@pytest.mark.asyncio
async def test_enrich_event_api_failure(webhook_handler, mock_jira_client):
    """Test enriching event when API call fails."""
    event = {
        'event_type': 'comment_created',
        'issue_key': 'TEST-789',
        'has_changelog': False,
        'issue_data': {'key': 'TEST-789'},
        'changelog_data': None
    }
    
    # Mock API failure
    mock_jira_client.fetch_issue.side_effect = Exception("API error")
    
    enriched = await webhook_handler.enrich_event(event)
    
    # Should return original event on failure
    assert enriched == event


@pytest.mark.asyncio
async def test_process_webhook_event_success(webhook_handler, mock_jira_client, mock_analytics_store):
    """Test successful webhook event processing."""
    payload = {
        "webhookEvent": "jira:issue_updated",
        "timestamp": "2024-01-01T12:00:00Z",
        "issue": {
            "key": "TEST-123",
            "fields": {
                "project": {"key": "TEST"},
                "issuetype": {"name": "Story"},
                "summary": "Test issue",
                "description": "Test description",
                "status": {"name": "In Progress"},
                "created": "2024-01-01T10:00:00Z",
                "updated": "2024-01-01T12:00:00Z",
                "reporter": {
                    "accountId": "user1",
                    "displayName": "User One"
                },
                "assignee": {
                    "accountId": "user2",
                    "displayName": "User Two"
                },
                "labels": [],
                "components": [],
                "priority": {"name": "Medium"},
                "resolution": None
            }
        },
        "changelog": {
            "histories": []
        }
    }
    
    # Compute valid signature
    raw_payload = json.dumps(payload).encode('utf-8')
    signature = hmac.new(
        key=b"test_secret_key",
        msg=raw_payload,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    result = await webhook_handler.process_webhook_event(
        payload=payload,
        signature=signature,
        raw_payload=raw_payload
    )
    
    assert result['status'] == 'success'
    assert result['event_type'] == 'jira:issue_updated'
    assert result['issue_key'] == 'TEST-123'
    assert 'Successfully processed' in result['message']
    
    # Verify store was called
    mock_analytics_store.store_normalized_issue.assert_called_once()


@pytest.mark.asyncio
async def test_process_webhook_event_invalid_signature(webhook_handler):
    """Test webhook processing with invalid signature."""
    payload = {
        "webhookEvent": "jira:issue_updated",
        "issue": {"key": "TEST-123"}
    }
    
    raw_payload = json.dumps(payload).encode('utf-8')
    invalid_signature = "invalid_signature"
    
    with pytest.raises(WebhookSignatureError):
        await webhook_handler.process_webhook_event(
            payload=payload,
            signature=invalid_signature,
            raw_payload=raw_payload
        )


@pytest.mark.asyncio
async def test_process_webhook_event_unsupported_type(webhook_handler):
    """Test webhook processing with unsupported event type."""
    payload = {
        "webhookEvent": "unsupported:event",
        "timestamp": "2024-01-01T12:00:00Z"
    }
    
    result = await webhook_handler.process_webhook_event(payload=payload)
    
    assert result['status'] == 'skipped'
    assert 'not supported' in result['message']


def test_get_supported_events(webhook_handler):
    """Test getting list of supported webhook events."""
    events = webhook_handler.get_supported_events()
    
    assert isinstance(events, list)
    assert len(events) == len(SUPPORTED_EVENT_TYPES)
    assert 'jira:issue_created' in events
    assert 'jira:issue_updated' in events
    assert 'comment_created' in events
    assert 'comment_updated' in events
