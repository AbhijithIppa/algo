"""
Delta Polling functionality for JIRA connector.

This module provides incremental sync capabilities by querying JIRA for issues
updated since the last checkpoint. It includes periodic scheduling, deduplication,
and checkpoint management.
"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
import asyncio

from .client import JiraClient
from .config import ConnectorConfig
from src.normalizer.normalizer import normalize_issue
from src.storage.analytics_store import AnalyticsStore

logger = logging.getLogger(__name__)


class DeltaPollService:
    """
    Service for incremental delta polling of JIRA issues.
    
    Queries JIRA for issues updated since the last checkpoint,
    deduplicates against existing records, and updates the checkpoint
    after successful processing.
    """
    
    def __init__(
        self,
        config: ConnectorConfig,
        client: Optional[JiraClient] = None,
        store: Optional[AnalyticsStore] = None
    ):
        """
        Initialize the DeltaPollService.
        
        Args:
            config: Connector configuration
            client: Optional JiraClient instance (creates new if None)
            store: Optional AnalyticsStore instance (creates new if None)
        """
        self.config = config
        self.client = client or JiraClient(config)
        self.store = store or AnalyticsStore()
        self._client_owned = client is None
        self._polling_task: Optional[asyncio.Task] = None
        self._stop_polling = False
    
    async def close(self) -> None:
        """Close resources and stop polling if owned by this service."""
        self._stop_polling = True
        if self._polling_task:
            self._polling_task.cancel()
            try:
                await self._polling_task
            except asyncio.CancelledError:
                pass
        
        if self._client_owned and self.client:
            await self.client.close()
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    async def delta_poll(
        self,
        project_key: str,
        jql_filter: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Perform incremental delta poll for a project.
        
        This method:
        1. Retrieves the last checkpoint timestamp for the project
        2. Constructs JQL query with updated >= checkpoint filter
        3. Paginates through all matching issues
        4. Deduplicates against existing records before upserting
        5. Updates checkpoint after successful poll
        
        Args:
            project_key: JIRA project key (e.g., "PROJ")
            jql_filter: Optional additional JQL filter to apply
        
        Returns:
            Dictionary with delta poll statistics:
                - total_issues: Total number of issues found
                - new_issues: Number of new issues
                - updated_issues: Number of updated issues
                - skipped_issues: Number of skipped (duplicate) issues
                - pages_processed: Number of pages processed
                - previous_checkpoint: Previous checkpoint timestamp
                - new_checkpoint: New checkpoint timestamp
                - errors: List of errors encountered
        
        Requirements: 4.1, 4.2, 4.3, 4.4
        """
        logger.info(f"Starting delta poll for project: {project_key}")
        
        # Get last checkpoint
        checkpoint = self.store.get_checkpoint(
            project=project_key,
            sync_type='delta_poll'
        )
        
        # If no checkpoint exists, initialize it to a reasonable default
        if checkpoint is None:
            logger.warning(
                f"No checkpoint found for project {project_key}. "
                f"Initializing checkpoint to current time."
            )
            self.store.initialize_checkpoint(
                project=project_key,
                sync_type='delta_poll'
            )
            checkpoint = datetime.now(timezone.utc)
        
        logger.info(f"Using checkpoint: {checkpoint}")
        
        # Statistics tracking
        stats = {
            'total_issues': 0,
            'new_issues': 0,
            'updated_issues': 0,
            'skipped_issues': 0,
            'pages_processed': 0,
            'previous_checkpoint': checkpoint,
            'new_checkpoint': checkpoint,
            'errors': []
        }
        
        # Construct JQL query with checkpoint filter
        jql = self._build_jql_query(project_key, checkpoint, jql_filter)
        logger.info(f"Using JQL query: {jql}")
        
        # Fetch first page to get total count
        try:
            first_page = await self.client.search_issues(
                jql=jql,
                start_at=0,
                max_results=self.config.batch_size,
                expand=['changelog']
            )
            
            stats['total_issues'] = first_page.get('total', 0)
            
            if stats['total_issues'] == 0:
                logger.info(
                    f"No updated issues found for project {project_key} "
                    f"since checkpoint {checkpoint}"
                )
                return stats
            
            logger.info(
                f"Found {stats['total_issues']} updated issues for project {project_key}. "
                f"Processing in batches of {self.config.batch_size}"
            )
            
        except Exception as e:
            error_msg = f"Failed to fetch first page: {e}"
            logger.error(error_msg, exc_info=True)
            stats['errors'].append(error_msg)
            return stats
        
        # Process pages
        current_start = 0
        latest_update: Optional[datetime] = checkpoint
        
        while current_start < stats['total_issues']:
            try:
                # Fetch page (reuse first page if current_start == 0)
                if current_start == 0 and 'issues' in first_page:
                    page_data = first_page
                else:
                    page_data = await self.client.search_issues(
                        jql=jql,
                        start_at=current_start,
                        max_results=self.config.batch_size,
                        expand=['changelog']
                    )
                
                issues = page_data.get('issues', [])
                
                if not issues:
                    logger.warning(f"No issues returned at startAt={current_start}")
                    break
                
                # Process page with deduplication
                page_stats = await self._process_page_with_deduplication(
                    issues=issues,
                    project_key=project_key
                )
                
                # Update statistics
                stats['new_issues'] += page_stats['new_issues']
                stats['updated_issues'] += page_stats['updated_issues']
                stats['skipped_issues'] += page_stats['skipped_issues']
                stats['pages_processed'] += 1
                stats['errors'].extend(page_stats['errors'])
                
                # Track latest update timestamp
                if page_stats['latest_update']:
                    if latest_update is None or page_stats['latest_update'] > latest_update:
                        latest_update = page_stats['latest_update']
                
                # Log progress
                logger.info(
                    f"Processed page {stats['pages_processed']}: "
                    f"{current_start + len(issues)}/{stats['total_issues']} issues "
                    f"(new: {page_stats['new_issues']}, "
                    f"updated: {page_stats['updated_issues']}, "
                    f"skipped: {page_stats['skipped_issues']})"
                )
                
                # Move to next page
                current_start += self.config.batch_size
                
            except Exception as e:
                error_msg = f"Error processing page at startAt={current_start}: {e}"
                logger.error(error_msg, exc_info=True)
                stats['errors'].append(error_msg)
                
                # Continue to next page despite error
                current_start += self.config.batch_size
        
        # Update checkpoint after successful poll
        if latest_update and latest_update > checkpoint:
            try:
                self.store.set_checkpoint(
                    project=project_key,
                    timestamp=latest_update,
                    sync_type='delta_poll',
                    metadata={
                        'total_issues': stats['total_issues'],
                        'new_issues': stats['new_issues'],
                        'updated_issues': stats['updated_issues'],
                        'skipped_issues': stats['skipped_issues']
                    }
                )
                stats['new_checkpoint'] = latest_update
                logger.info(f"Updated checkpoint to {latest_update}")
            except Exception as e:
                error_msg = f"Failed to update checkpoint: {e}"
                logger.error(error_msg, exc_info=True)
                stats['errors'].append(error_msg)
        
        logger.info(
            f"Delta poll completed for project {project_key}: "
            f"processed {stats['total_issues']} issues "
            f"(new: {stats['new_issues']}, "
            f"updated: {stats['updated_issues']}, "
            f"skipped: {stats['skipped_issues']}) "
            f"in {stats['pages_processed']} pages "
            f"with {len(stats['errors'])} errors"
        )
        
        return stats
    
    async def _process_page_with_deduplication(
        self,
        issues: List[Dict[str, Any]],
        project_key: str
    ) -> Dict[str, Any]:
        """
        Process a page of issues with deduplication logic.
        
        Checks if each issue already exists in the database and compares
        the updated_at timestamp to determine if it needs to be updated.
        
        Args:
            issues: List of raw JIRA issue objects
            project_key: Project key for logging
        
        Returns:
            Dictionary with page statistics:
                - new_issues: Number of new issues inserted
                - updated_issues: Number of existing issues updated
                - skipped_issues: Number of issues skipped (no changes)
                - latest_update: Latest updated_at timestamp
                - errors: List of errors encountered
        """
        page_stats = {
            'new_issues': 0,
            'updated_issues': 0,
            'skipped_issues': 0,
            'latest_update': None,
            'errors': []
        }
        
        # Track latest update timestamp
        latest_update: Optional[datetime] = None
        
        for raw_issue in issues:
            try:
                issue_key = raw_issue.get('key', 'unknown')
                
                # Normalize issue
                normalized = normalize_issue(raw_issue)
                
                # Track latest update timestamp
                if normalized.updated_at:
                    if latest_update is None or normalized.updated_at > latest_update:
                        latest_update = normalized.updated_at
                
                # Check if issue exists in database
                existing_issue = self.store.get_issue(normalized.issue_id)
                
                if existing_issue is None:
                    # New issue - insert it
                    self.store.store_normalized_issue(normalized)
                    page_stats['new_issues'] += 1
                    logger.debug(f"Inserted new issue: {issue_key}")
                    
                elif existing_issue['updated_at'] < normalized.updated_at:
                    # Existing issue with older timestamp - update it
                    self.store.store_normalized_issue(normalized)
                    page_stats['updated_issues'] += 1
                    logger.debug(
                        f"Updated issue: {issue_key} "
                        f"(old: {existing_issue['updated_at']}, "
                        f"new: {normalized.updated_at})"
                    )
                    
                else:
                    # Existing issue is up-to-date - skip it
                    page_stats['skipped_issues'] += 1
                    logger.debug(
                        f"Skipped issue: {issue_key} "
                        f"(already up-to-date: {existing_issue['updated_at']})"
                    )
                
            except Exception as e:
                issue_key = raw_issue.get('key', 'unknown')
                error_msg = f"Failed to process issue {issue_key}: {e}"
                logger.error(error_msg, exc_info=True)
                page_stats['errors'].append(error_msg)
        
        page_stats['latest_update'] = latest_update
        return page_stats
    
    def _build_jql_query(
        self,
        project_key: str,
        checkpoint: datetime,
        additional_filter: Optional[str] = None
    ) -> str:
        """
        Build JQL query for delta poll with checkpoint filter.
        
        Args:
            project_key: JIRA project key
            checkpoint: Last checkpoint timestamp
            additional_filter: Optional additional JQL filter
        
        Returns:
            JQL query string with updated >= checkpoint filter
        
        Requirements: 4.1
        """
        # Format checkpoint for JQL (JIRA expects format: "YYYY-MM-DD HH:mm")
        checkpoint_str = checkpoint.strftime("%Y-%m-%d %H:%M")
        
        # Base query: issues in project updated since checkpoint
        jql = f'project = {project_key} AND updated >= "{checkpoint_str}" ORDER BY updated ASC'
        
        # Add additional filter if provided
        if additional_filter:
            # Insert filter before ORDER BY
            jql = (
                f'project = {project_key} AND updated >= "{checkpoint_str}" '
                f'AND ({additional_filter}) ORDER BY updated ASC'
            )
        
        return jql
    
    async def delta_poll_all_projects(self) -> Dict[str, Any]:
        """
        Perform delta poll for all configured projects.
        
        Returns:
            Dictionary with overall statistics for all projects
        """
        logger.info(
            f"Starting delta poll for all configured projects: {self.config.projects}"
        )
        
        overall_stats = {
            'projects': {},
            'total_issues': 0,
            'total_new': 0,
            'total_updated': 0,
            'total_skipped': 0,
            'total_errors': 0
        }
        
        for project_key in self.config.projects:
            try:
                project_stats = await self.delta_poll(project_key)
                overall_stats['projects'][project_key] = project_stats
                overall_stats['total_issues'] += project_stats['total_issues']
                overall_stats['total_new'] += project_stats['new_issues']
                overall_stats['total_updated'] += project_stats['updated_issues']
                overall_stats['total_skipped'] += project_stats['skipped_issues']
                overall_stats['total_errors'] += len(project_stats['errors'])
            except Exception as e:
                error_msg = f"Failed to delta poll project {project_key}: {e}"
                logger.error(error_msg, exc_info=True)
                overall_stats['projects'][project_key] = {
                    'error': error_msg
                }
                overall_stats['total_errors'] += 1
        
        logger.info(
            f"Delta poll completed for all projects: "
            f"processed {overall_stats['total_issues']} issues "
            f"(new: {overall_stats['total_new']}, "
            f"updated: {overall_stats['total_updated']}, "
            f"skipped: {overall_stats['total_skipped']}) "
            f"with {overall_stats['total_errors']} errors"
        )
        
        return overall_stats
    
    async def start_periodic_polling(self) -> None:
        """
        Start periodic delta polling for all configured projects.
        
        Runs delta poll at the configured interval (poll_interval_minutes).
        This method runs indefinitely until stop_periodic_polling() is called
        or the service is closed.
        
        Requirements: 4.4
        """
        logger.info(
            f"Starting periodic delta polling with interval: "
            f"{self.config.poll_interval_minutes} minutes"
        )
        
        self._stop_polling = False
        
        while not self._stop_polling:
            try:
                # Perform delta poll for all projects
                await self.delta_poll_all_projects()
                
                # Wait for the configured interval
                logger.info(
                    f"Waiting {self.config.poll_interval_minutes} minutes "
                    f"until next poll..."
                )
                await asyncio.sleep(self.config.poll_interval_minutes * 60)
                
            except asyncio.CancelledError:
                logger.info("Periodic polling cancelled")
                break
            except Exception as e:
                logger.error(
                    f"Error in periodic polling: {e}",
                    exc_info=True
                )
                # Wait before retrying to avoid tight error loop
                await asyncio.sleep(60)
    
    def start_periodic_polling_background(self) -> asyncio.Task:
        """
        Start periodic polling as a background task.
        
        Returns:
            asyncio.Task: The background polling task
        
        Requirements: 4.4
        """
        if self._polling_task and not self._polling_task.done():
            logger.warning("Periodic polling is already running")
            return self._polling_task
        
        self._polling_task = asyncio.create_task(self.start_periodic_polling())
        logger.info("Started periodic polling as background task")
        return self._polling_task
    
    async def stop_periodic_polling(self) -> None:
        """
        Stop periodic polling gracefully.
        """
        logger.info("Stopping periodic polling...")
        self._stop_polling = True
        
        if self._polling_task:
            self._polling_task.cancel()
            try:
                await self._polling_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Periodic polling stopped")
