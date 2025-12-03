"""
Webhook Handler Module

This module provides webhook event handling for JIRA webhooks.
It validates webhook signatures, parses event payloads, enriches events
with missing data, and stores normalized data to the analytics store.
"""

import logging
import hmac
import hashlib
from typing import Dict, Any, Optional, List
from datetime import datetime

from src.connector.client import JiraClient
from src.connector.config import ConnectorConfig
from src.normalizer.normalizer import normalize_issue
from src.storage.analytics_store import AnalyticsStore

logger = logging.getLogger(__name__)


# Supported webhook event types
SUPPORTED_EVENT_TYPES = [
    'jira:issue_created',
    'jira:issue_updated',
    'comment_created',
    'comment_updated',
    'jira:version_released'
]


class WebhookSignatureError(Exception):
    """Raised when webhook signature validation fails."""
    pass


class WebhookHandler:
    """
    Handler for JIRA webhook events.
    
    Validates webhook signatures, parses event payloads, enriches events
    missing changelog data, normalizes issues, and stores to analytics store.
    """
    
    def __init__(
        self,
        config: ConnectorConfig,
        jira_client: JiraClient,
        analytics_store: AnalyticsStore
    ):
        """
        Initialize the webhook handler.
        
        Args:
            config: Connector configuration
            jira_client: JIRA API client for enrichment
            analytics_store: Analytics store for persisting data
        """
        self.config = config
        self.jira_client = jira_client
        self.analytics_store = analytics_store
        self.webhook_secret = config.webhook_secret
    
    def validate_signature(
        self,
        payload: bytes,
        signature: str
    ) -> bool:
        """
        Validate webhook signature using HMAC-SHA256.
        
        Args:
            payload: Raw webhook payload bytes
            signature: Signature from webhook header
            
        Returns:
            True if signature is valid, False otherwise
            
        Requirements: 3.2, 16.4
        """
        try:
            # Compute expected signature
            expected_signature = hmac.new(
                key=self.webhook_secret.encode('utf-8'),
                msg=payload,
                digestmod=hashlib.sha256
            ).hexdigest()
            
            # Compare signatures (constant-time comparison)
            is_valid = hmac.compare_digest(signature, expected_signature)
            
            if not is_valid:
                logger.warning(
                    f"Webhook signature validation failed. "
                    f"Expected: {expected_signature[:10]}..., "
                    f"Received: {signature[:10]}..."
                )
            
            return is_valid
            
        except Exception as e:
            logger.error(f"Error validating webhook signature: {e}")
            return False
    
    def parse_event_payload(
        self,
        payload: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Parse webhook event payload and extract relevant information.
        
        Args:
            payload: Webhook event payload dictionary
            
        Returns:
            Parsed event data or None if parsing fails
            
        Requirements: 3.1
        """
        try:
            webhook_event = payload.get('webhookEvent', '')
            
            # Validate event type
            if webhook_event not in SUPPORTED_EVENT_TYPES:
                logger.warning(f"Unsupported webhook event type: {webhook_event}")
                return None
            
            # Extract issue data
            issue_data = None
            changelog_data = None
            
            if webhook_event in ['jira:issue_created', 'jira:issue_updated']:
                issue_data = payload.get('issue')
                changelog_data = payload.get('changelog')
                
            elif webhook_event in ['comment_created', 'comment_updated']:
                # For comment events, issue is nested
                comment_data = payload.get('comment', {})
                issue_data = comment_data.get('issue') or payload.get('issue')
                # Comment events typically don't include changelog
                changelog_data = None
            
            elif webhook_event == 'jira:version_released':
                # Version events may not have issue data
                version_data = payload.get('version')
                logger.info(f"Version released: {version_data}")
                # For PoC, we'll skip version events
                return None
            
            if not issue_data:
                logger.warning(f"No issue data in webhook event: {webhook_event}")
                return None
            
            return {
                'event_type': webhook_event,
                'issue_key': issue_data.get('key'),
                'issue_data': issue_data,
                'changelog_data': changelog_data,
                'has_changelog': changelog_data is not None,
                'timestamp': payload.get('timestamp', datetime.now().isoformat())
            }
            
        except Exception as e:
            logger.error(f"Error parsing webhook payload: {e}")
            return None
    
    async def enrich_event(
        self,
        event: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Enrich webhook event with missing data by calling JIRA API.
        
        If the event is missing changelog data, fetches the full issue
        with changelog from JIRA API.
        
        Args:
            event: Parsed webhook event
            
        Returns:
            Enriched event with complete data
            
        Requirements: 3.3
        """
        try:
            # Check if we need to enrich with changelog
            if not event.get('has_changelog'):
                issue_key = event.get('issue_key')
                
                if not issue_key:
                    logger.warning("Cannot enrich event without issue key")
                    return event
                
                logger.info(
                    f"Enriching webhook event for {issue_key} "
                    f"(missing changelog)"
                )
                
                # Fetch full issue with changelog
                full_issue = await self.jira_client.fetch_issue(
                    issue_key=issue_key,
                    expand=['changelog']
                )
                
                # Update event with enriched data
                event['issue_data'] = full_issue
                event['changelog_data'] = full_issue.get('changelog')
                event['has_changelog'] = True
                
                logger.info(f"Successfully enriched event for {issue_key}")
            
            return event
            
        except Exception as e:
            logger.error(
                f"Error enriching webhook event for "
                f"{event.get('issue_key')}: {e}"
            )
            # Return original event even if enrichment fails
            return event
    
    async def process_webhook_event(
        self,
        payload: Dict[str, Any],
        signature: Optional[str] = None,
        raw_payload: Optional[bytes] = None
    ) -> Dict[str, Any]:
        """
        Process a complete webhook event.
        
        Validates signature, parses payload, enriches with missing data,
        normalizes issue, and stores to analytics store.
        
        Args:
            payload: Webhook event payload dictionary
            signature: Webhook signature for validation (optional)
            raw_payload: Raw payload bytes for signature validation (optional)
            
        Returns:
            Processing result with status and details
            
        Raises:
            WebhookSignatureError: If signature validation fails
            
        Requirements: 3.1, 3.2, 3.3, 3.4, 3.5
        """
        result = {
            'status': 'success',
            'event_type': None,
            'issue_key': None,
            'message': None,
            'error': None
        }
        
        try:
            # Validate signature if provided
            if signature and raw_payload:
                if not self.validate_signature(raw_payload, signature):
                    raise WebhookSignatureError("Invalid webhook signature")
                logger.info("Webhook signature validated successfully")
            
            # Parse event payload
            event = self.parse_event_payload(payload)
            
            if not event:
                result['status'] = 'skipped'
                result['message'] = 'Event type not supported or no issue data'
                logger.info(f"Webhook event skipped: {result['message']}")
                return result
            
            result['event_type'] = event['event_type']
            result['issue_key'] = event['issue_key']
            
            # Enrich event with missing data
            enriched_event = await self.enrich_event(event)
            
            # Normalize issue data
            logger.info(f"Normalizing issue {enriched_event['issue_key']}")
            normalized_issue = normalize_issue(enriched_event['issue_data'])
            
            # Store normalized data with idempotency
            logger.info(f"Storing normalized issue {normalized_issue.issue_id}")
            self.analytics_store.store_normalized_issue(normalized_issue)
            
            result['message'] = f"Successfully processed webhook for {result['issue_key']}"
            logger.info(
                f"Webhook processed successfully: "
                f"event_type={result['event_type']}, "
                f"issue_key={result['issue_key']}"
            )
            
        except WebhookSignatureError as e:
            result['status'] = 'error'
            result['error'] = 'signature_validation_failed'
            result['message'] = str(e)
            logger.error(f"Webhook signature validation failed: {e}")
            raise
            
        except Exception as e:
            result['status'] = 'error'
            result['error'] = type(e).__name__
            result['message'] = str(e)
            logger.error(
                f"Error processing webhook event: "
                f"error_type={type(e).__name__}, "
                f"error={str(e)}, "
                f"event_type={result.get('event_type')}, "
                f"issue_key={result.get('issue_key')}"
            )
        
        return result
    
    def get_supported_events(self) -> List[str]:
        """
        Get list of supported webhook event types.
        
        Returns:
            List of supported event type strings
            
        Requirements: 3.1
        """
        return SUPPORTED_EVENT_TYPES.copy()
