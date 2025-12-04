"""
Backfill functionality for JIRA connector.

This module provides the backfill_project() method for performing initial bulk
import of historical JIRA data with pagination, progress tracking, and checkpoint
management.
"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime
from tqdm import tqdm

from .client import JiraClient
from .config import ConnectorConfig
from src.normalizer.normalizer import normalize_issue
from src.storage.analytics_store import AnalyticsStore

logger = logging.getLogger(__name__)


class BackfillService:
    """
    Service for backfilling historical JIRA data.
    
    Handles pagination through JIRA search results, normalization,
    storage, and checkpoint management with progress tracking.
    """
    
    def __init__(
        self,
        config: ConnectorConfig,
        client: Optional[JiraClient] = None,
        store: Optional[AnalyticsStore] = None
    ):
        """
        Initialize the BackfillService.
        
        Args:
            config: Connector configuration
            client: Optional JiraClient instance (creates new if None)
            store: Optional AnalyticsStore instance (creates new if None)
        """
        self.config = config
        self.client = client or JiraClient(config)
        self.store = store or AnalyticsStore()
        self._client_owned = client is None
    
    async def close(self) -> None:
        """Close resources if owned by this service."""
        if self._client_owned and self.client:
            await self.client.close()
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    async def backfill_project(
        self,
        project_key: str,
        jql_filter: Optional[str] = None,
        start_at: int = 0
    ) -> Dict[str, Any]:
        """
        Perform backfill of historical JIRA data for a project.
        
        This method:
        1. Constructs JQL query for the project
        2. Paginates through all search results
        3. Normalizes each issue
        4. Stores issues in batches
        5. Updates checkpoint after each page
        6. Provides progress tracking with tqdm
        
        Args:
            project_key: JIRA project key (e.g., "PROJ")
            jql_filter: Optional additional JQL filter to apply
            start_at: Starting index for pagination (default: 0)
        
        Returns:
            Dictionary with backfill statistics:
                - total_issues: Total number of issues found
                - processed_issues: Number of issues processed
                - pages_processed: Number of pages processed
                - latest_checkpoint: Latest checkpoint timestamp
                - errors: List of errors encountered
        
        Requirements: 2.1, 2.2, 2.3, 2.4, 5.5
        """
        logger.info(f"Starting backfill for project: {project_key}")
        
        # Initialize checkpoint for the project
        self.store.initialize_checkpoint(
            project=project_key,
            sync_type='backfill'
        )
        
        # Construct JQL query
        jql = self._build_jql_query(project_key, jql_filter)
        logger.info(f"Using JQL query: {jql}")
        
        # Statistics tracking
        stats = {
            'total_issues': 0,
            'processed_issues': 0,
            'pages_processed': 0,
            'latest_checkpoint': None,
            'errors': []
        }
        
        # Fetch first page to get total count
        try:
            first_page = await self.client.search_issues(
                jql=jql,
                start_at=start_at,
                max_results=self.config.batch_size,
                expand=['changelog']
            )
            
            # Get total from response - handle both 'total' and actual issues count
            stats['total_issues'] = first_page.get('total', 0)
            issues_in_page = len(first_page.get('issues', []))
            
            # If total is 0 but we have issues, use the issues count
            if stats['total_issues'] == 0 and issues_in_page > 0:
                logger.warning(f"API returned total=0 but found {issues_in_page} issues. Using actual count.")
                stats['total_issues'] = issues_in_page
            
            if stats['total_issues'] == 0 and issues_in_page == 0:
                logger.info(f"No issues found for project {project_key}")
                return stats
            
            logger.info(
                f"Found {stats['total_issues']} total issues for project {project_key}. "
                f"Processing in batches of {self.config.batch_size}"
            )
            
        except Exception as e:
            error_msg = f"Failed to fetch first page: {e}"
            logger.error(error_msg)
            stats['errors'].append(error_msg)
            return stats
        
        # Process pages with progress bar
        current_start = start_at
        
        with tqdm(
            total=stats['total_issues'],
            desc=f"Backfilling {project_key}",
            unit="issues",
            initial=start_at
        ) as pbar:
            
            while current_start < stats['total_issues']:
                try:
                    # Fetch page (reuse first page if current_start == start_at)
                    if current_start == start_at and 'issues' in first_page:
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
                    
                    # Process page
                    page_stats = await self._process_page(
                        issues=issues,
                        project_key=project_key
                    )
                    
                    # Update statistics
                    stats['processed_issues'] += page_stats['processed']
                    stats['pages_processed'] += 1
                    stats['latest_checkpoint'] = page_stats['latest_checkpoint']
                    stats['errors'].extend(page_stats['errors'])
                    
                    # Update progress bar
                    pbar.update(len(issues))
                    
                    # Log progress
                    logger.info(
                        f"Processed page {stats['pages_processed']}: "
                        f"{stats['processed_issues']}/{stats['total_issues']} issues "
                        f"(checkpoint: {stats['latest_checkpoint']})"
                    )
                    
                    # Move to next page
                    current_start += self.config.batch_size
                    
                except Exception as e:
                    error_msg = f"Error processing page at startAt={current_start}: {e}"
                    logger.error(error_msg, exc_info=True)
                    stats['errors'].append(error_msg)
                    
                    # Continue to next page despite error
                    current_start += self.config.batch_size
        
        logger.info(
            f"Backfill completed for project {project_key}: "
            f"processed {stats['processed_issues']}/{stats['total_issues']} issues "
            f"in {stats['pages_processed']} pages "
            f"with {len(stats['errors'])} errors"
        )
        
        return stats
    
    async def _process_page(
        self,
        issues: List[Dict[str, Any]],
        project_key: str
    ) -> Dict[str, Any]:
        """
        Process a page of issues: normalize and store in database.
        
        Args:
            issues: List of raw JIRA issue objects
            project_key: Project key for checkpoint management
        
        Returns:
            Dictionary with page statistics:
                - processed: Number of issues successfully processed
                - latest_checkpoint: Latest updated_at timestamp
                - errors: List of errors encountered
        """
        page_stats = {
            'processed': 0,
            'latest_checkpoint': None,
            'errors': []
        }
        
        # Track latest update timestamp for checkpoint
        latest_update: Optional[datetime] = None
        
        # Batch storage: collect normalized issues
        normalized_issues: List[Any] = []
        
        for raw_issue in issues:
            try:
                # Normalize issue
                normalized = normalize_issue(raw_issue)
                normalized_issues.append(normalized)
                
                # Track latest update timestamp
                if normalized.updated_at:
                    if latest_update is None or normalized.updated_at > latest_update:
                        latest_update = normalized.updated_at
                
                page_stats['processed'] += 1
                
            except Exception as e:
                issue_key = raw_issue.get('key', 'unknown')
                error_msg = f"Failed to normalize issue {issue_key}: {e}"
                logger.error(error_msg)
                page_stats['errors'].append(error_msg)
        
        # Batch write to database
        if normalized_issues:
            try:
                await self._batch_store_issues(normalized_issues)
                logger.debug(f"Batch stored {len(normalized_issues)} issues")
            except Exception as e:
                error_msg = f"Failed to batch store issues: {e}"
                logger.error(error_msg, exc_info=True)
                page_stats['errors'].append(error_msg)
        
        # Update checkpoint after successful page processing
        if latest_update:
            try:
                self.store.set_checkpoint(
                    project=project_key,
                    timestamp=latest_update,
                    sync_type='backfill',
                    metadata={
                        'issues_processed': page_stats['processed'],
                        'batch_size': len(issues)
                    }
                )
                page_stats['latest_checkpoint'] = latest_update
                logger.debug(f"Updated checkpoint to {latest_update}")
            except Exception as e:
                error_msg = f"Failed to update checkpoint: {e}"
                logger.error(error_msg)
                page_stats['errors'].append(error_msg)
        
        return page_stats
    
    async def _batch_store_issues(
        self,
        normalized_issues: List[Any]
    ) -> None:
        """
        Store a batch of normalized issues efficiently using transactions.
        
        Args:
            normalized_issues: List of NormalizedIssue objects
        """
        # Use a single transaction for the entire batch
        with self.store.transaction() as conn:
            for issue in normalized_issues:
                try:
                    self.store.store_normalized_issue(issue, conn=conn)
                except Exception as e:
                    logger.error(
                        f"Failed to store issue {issue.issue_id} in batch: {e}",
                        exc_info=True
                    )
                    # Continue with other issues in the batch
                    continue
    
    def _build_jql_query(
        self,
        project_key: str,
        additional_filter: Optional[str] = None
    ) -> str:
        """
        Build JQL query for backfill.
        
        Args:
            project_key: JIRA project key
            additional_filter: Optional additional JQL filter
        
        Returns:
            JQL query string
        """
        # Base query: all issues in the project, ordered by updated date
        jql = f"project = {project_key} ORDER BY updated ASC"
        
        # Add additional filter if provided
        if additional_filter:
            # Insert filter before ORDER BY
            jql = f"project = {project_key} AND ({additional_filter}) ORDER BY updated ASC"
        
        return jql
    
    async def backfill_all_projects(self) -> Dict[str, Any]:
        """
        Backfill all projects configured in the connector.
        
        Returns:
            Dictionary with overall statistics for all projects
        """
        logger.info(f"Starting backfill for all configured projects: {self.config.projects}")
        
        overall_stats = {
            'projects': {},
            'total_issues': 0,
            'total_processed': 0,
            'total_errors': 0
        }
        
        for project_key in self.config.projects:
            try:
                project_stats = await self.backfill_project(project_key)
                overall_stats['projects'][project_key] = project_stats
                overall_stats['total_issues'] += project_stats['total_issues']
                overall_stats['total_processed'] += project_stats['processed_issues']
                overall_stats['total_errors'] += len(project_stats['errors'])
            except Exception as e:
                error_msg = f"Failed to backfill project {project_key}: {e}"
                logger.error(error_msg, exc_info=True)
                overall_stats['projects'][project_key] = {
                    'error': error_msg
                }
                overall_stats['total_errors'] += 1
        
        logger.info(
            f"Backfill completed for all projects: "
            f"processed {overall_stats['total_processed']}/{overall_stats['total_issues']} issues "
            f"with {overall_stats['total_errors']} errors"
        )
        
        return overall_stats
