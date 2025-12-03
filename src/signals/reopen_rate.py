"""
Reopen Rate Signal Computer.

Computes the percentage of resolved issues that are subsequently reopened.
"""

import logging
from typing import List, Optional
from datetime import datetime, timedelta

from .base import SignalComputer, Signal

logger = logging.getLogger(__name__)


class ReopenRateComputer(SignalComputer):
    """
    Computes reopen rate for issues.
    
    Reopen rate is the percentage of resolved issues that transition
    back to an unresolved status within a time window.
    
    Requirements: 10.1, 10.2, 10.3, 10.4
    """
    
    @property
    def name(self) -> str:
        """Return the signal name."""
        return "reopen_rate"
    
    def compute(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        **kwargs
    ) -> List[Signal]:
        """
        Compute reopen rate for a time window.
        
        This method:
        1. Counts issues that transitioned from resolved to unresolved
        2. Counts total resolved issues in the time window
        3. Calculates percentage: (reopened / resolved) * 100
        4. Handles division by zero (returns 0)
        
        Args:
            project: Optional project key to filter by
            window_start: Start of time window (default: 30 days ago)
            window_end: End of time window (default: now)
        
        Returns:
            List with single Signal object containing reopen rate percentage
        
        Requirements: 10.1, 10.2, 10.3, 10.4
        """
        # Set default time window if not provided
        if window_end is None:
            window_end = datetime.now()
        if window_start is None:
            window_start = window_end - timedelta(days=30)
        
        logger.info(
            f"Computing reopen rate: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query to compute reopen rate
        query = """
            WITH reopened AS (
                SELECT DISTINCT c.issue_id
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
                  AND c.from_val IN ('Done', 'Resolved', 'Closed')
                  AND c.to_val NOT IN ('Done', 'Resolved', 'Closed')
                  AND c.at >= %s
                  AND c.at <= %s
        """
        
        params = [window_start, window_end]
        
        # Add project filter for reopened
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            ),
            resolved AS (
                SELECT DISTINCT c.issue_id
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
                  AND c.to_val IN ('Done', 'Resolved', 'Closed')
                  AND c.at >= %s
                  AND c.at <= %s
        """
        
        # Add window parameters for resolved
        params.extend([window_start, window_end])
        
        # Add project filter for resolved
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            )
            SELECT 
                COUNT(DISTINCT r.issue_id) AS reopened_count,
                COUNT(DISTINCT res.issue_id) AS resolved_count,
                (COUNT(DISTINCT r.issue_id)::FLOAT / NULLIF(COUNT(DISTINCT res.issue_id), 0)) * 100 AS reopen_rate_pct
            FROM resolved res
            LEFT JOIN reopened r ON res.issue_id = r.issue_id
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            if not results:
                logger.warning("No reopen rate data found")
                return []
            
            row = results[0]
            reopened_count = int(row['reopened_count'] or 0)
            resolved_count = int(row['resolved_count'] or 0)
            reopen_rate_pct = float(row['reopen_rate_pct'] or 0.0)
            
            signal = Signal(
                issue_id=None,  # Aggregate signal
                signal_name=self.name,
                value=reopen_rate_pct,
                metadata={
                    'reopened_count': reopened_count,
                    'resolved_count': resolved_count,
                    'unit': 'percentage',
                    'aggregation': 'rate'
                },
                window_start=window_start,
                window_end=window_end
            )
            
            logger.info(
                f"Computed reopen rate: {reopen_rate_pct:.2f}% "
                f"({reopened_count} reopened out of {resolved_count} resolved)"
            )
            return [signal]
            
        except Exception as e:
            logger.error(f"Error computing reopen rate: {e}", exc_info=True)
            raise
    
    def get_reopened_issues(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None
    ) -> List[dict]:
        """
        Get list of issues that were reopened in the time window.
        
        Args:
            project: Optional project key to filter by
            window_start: Start of time window (default: 30 days ago)
            window_end: End of time window (default: now)
        
        Returns:
            List of dicts with issue details and reopen information
        """
        # Set default time window if not provided
        if window_end is None:
            window_end = datetime.now()
        if window_start is None:
            window_start = window_end - timedelta(days=30)
        
        logger.info(
            f"Getting reopened issues: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query
        query = """
            WITH reopen_events AS (
                SELECT 
                    c.issue_id,
                    c.at AS reopened_at,
                    c.from_val AS from_status,
                    c.to_val AS to_status,
                    ROW_NUMBER() OVER (PARTITION BY c.issue_id ORDER BY c.at DESC) AS rn
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
                  AND c.from_val IN ('Done', 'Resolved', 'Closed')
                  AND c.to_val NOT IN ('Done', 'Resolved', 'Closed')
                  AND c.at >= %s
                  AND c.at <= %s
        """
        
        params = [window_start, window_end]
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            )
            SELECT 
                re.issue_id,
                i.summary,
                i.status AS current_status,
                i.assignee_name,
                i.priority,
                re.reopened_at,
                re.from_status,
                re.to_status,
                EXTRACT(DAY FROM (NOW() - re.reopened_at)) AS days_since_reopen
            FROM reopen_events re
            INNER JOIN issues i ON re.issue_id = i.issue_id
            WHERE re.rn = 1
            ORDER BY re.reopened_at DESC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Found {len(results)} reopened issues")
            return results
            
        except Exception as e:
            logger.error(f"Error getting reopened issues: {e}", exc_info=True)
            raise
    
    def compute_by_assignee(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None
    ) -> List[Signal]:
        """
        Compute reopen rate grouped by assignee.
        
        Args:
            project: Optional project key to filter by
            window_start: Start of time window (default: 30 days ago)
            window_end: End of time window (default: now)
        
        Returns:
            List of Signal objects, one per assignee
        """
        # Set default time window if not provided
        if window_end is None:
            window_end = datetime.now()
        if window_start is None:
            window_start = window_end - timedelta(days=30)
        
        logger.info(
            f"Computing reopen rate by assignee: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query
        query = """
            WITH reopened AS (
                SELECT DISTINCT 
                    c.issue_id,
                    i.assignee_id,
                    i.assignee_name
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
                  AND c.from_val IN ('Done', 'Resolved', 'Closed')
                  AND c.to_val NOT IN ('Done', 'Resolved', 'Closed')
                  AND c.at >= %s
                  AND c.at <= %s
        """
        
        params = [window_start, window_end]
        
        # Add project filter for reopened
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            ),
            resolved AS (
                SELECT DISTINCT 
                    c.issue_id,
                    i.assignee_id,
                    i.assignee_name
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
                  AND c.to_val IN ('Done', 'Resolved', 'Closed')
                  AND c.at >= %s
                  AND c.at <= %s
        """
        
        # Add window parameters for resolved
        params.extend([window_start, window_end])
        
        # Add project filter for resolved
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            )
            SELECT 
                res.assignee_id,
                res.assignee_name,
                COUNT(DISTINCT r.issue_id) AS reopened_count,
                COUNT(DISTINCT res.issue_id) AS resolved_count,
                (COUNT(DISTINCT r.issue_id)::FLOAT / NULLIF(COUNT(DISTINCT res.issue_id), 0)) * 100 AS reopen_rate_pct
            FROM resolved res
            LEFT JOIN reopened r ON res.issue_id = r.issue_id AND res.assignee_id = r.assignee_id
            WHERE res.assignee_id IS NOT NULL
            GROUP BY res.assignee_id, res.assignee_name
            ORDER BY reopen_rate_pct DESC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Computed reopen rate for {len(results)} assignees")
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                signal = Signal(
                    issue_id=None,
                    signal_name=f"{self.name}_by_assignee",
                    value=float(row['reopen_rate_pct'] or 0.0),
                    metadata={
                        'assignee_id': row['assignee_id'],
                        'assignee_name': row['assignee_name'],
                        'reopened_count': int(row['reopened_count'] or 0),
                        'resolved_count': int(row['resolved_count'] or 0),
                        'unit': 'percentage',
                        'aggregation': 'rate'
                    },
                    window_start=window_start,
                    window_end=window_end
                )
                signals.append(signal)
            
            return signals
            
        except Exception as e:
            logger.error(f"Error computing reopen rate by assignee: {e}", exc_info=True)
            raise
