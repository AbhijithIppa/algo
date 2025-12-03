"""
Blocked Time Signal Computer.

Computes the total time an issue spends in "Blocked" status.
"""

import logging
from typing import List, Optional
from datetime import datetime

from .base import SignalComputer, Signal

logger = logging.getLogger(__name__)


class BlockedTimeComputer(SignalComputer):
    """
    Computes blocked time for issues.
    
    Blocked time is the sum of all durations an issue spends in "Blocked" status.
    For currently blocked issues, the duration is calculated up to the current time.
    
    Requirements: 8.1, 8.2, 8.3, 8.4, 8.5
    """
    
    @property
    def name(self) -> str:
        """Return the signal name."""
        return "blocked_time"
    
    def compute(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        **kwargs
    ) -> List[Signal]:
        """
        Compute blocked time for issues.
        
        This method:
        1. Queries changelogs for all status transitions
        2. Uses LEAD() window function to find when status changed from Blocked
        3. Sums all blocked periods for each issue
        4. For currently blocked issues, uses NOW() as end time
        5. Returns result in hours
        
        Args:
            project: Optional project key to filter by
            window_start: Optional start of time window (filters by issue updated_at)
            window_end: Optional end of time window (filters by issue updated_at)
        
        Returns:
            List of Signal objects with blocked time in hours
        
        Requirements: 8.1, 8.2, 8.3, 8.4, 8.5
        """
        logger.info(
            f"Computing blocked time: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query to compute blocked time
        query = """
            WITH status_periods AS (
                SELECT 
                    c.issue_id,
                    c.at AS start_time,
                    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
                    c.to_val AS status
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        # Add time window filters
        if window_start:
            query += " AND i.updated_at >= %s"
            params.append(window_start)
        
        if window_end:
            query += " AND i.updated_at <= %s"
            params.append(window_end)
        
        query += """
            ),
            blocked_periods AS (
                SELECT 
                    issue_id,
                    start_time,
                    COALESCE(end_time, NOW()) AS end_time,
                    status
                FROM status_periods
                WHERE status = 'Blocked'
            )
            SELECT 
                issue_id,
                SUM(EXTRACT(EPOCH FROM (end_time - start_time)) / 3600) AS blocked_hours,
                COUNT(*) AS blocked_period_count,
                MAX(CASE WHEN end_time > NOW() - INTERVAL '1 minute' THEN 1 ELSE 0 END) AS currently_blocked
            FROM blocked_periods
            GROUP BY issue_id
            ORDER BY blocked_hours DESC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Found {len(results)} issues with blocked time data")
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                signal = Signal(
                    issue_id=row['issue_id'],
                    signal_name=self.name,
                    value=float(row['blocked_hours']),
                    metadata={
                        'blocked_period_count': int(row['blocked_period_count']),
                        'currently_blocked': bool(row['currently_blocked']),
                        'unit': 'hours'
                    },
                    window_start=window_start,
                    window_end=window_end
                )
                signals.append(signal)
            
            logger.info(f"Computed blocked time for {len(signals)} issues")
            return signals
            
        except Exception as e:
            logger.error(f"Error computing blocked time: {e}", exc_info=True)
            raise
    
    def compute_total_blocked_hours_per_week(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None
    ) -> Optional[Signal]:
        """
        Compute total blocked hours per week across all issues.
        
        Args:
            project: Optional project key to filter by
            window_start: Optional start of time window
            window_end: Optional end of time window
        
        Returns:
            Signal object with blocked hours per week, or None if no data
        """
        logger.info(
            f"Computing blocked hours per week: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query
        query = """
            WITH status_periods AS (
                SELECT 
                    c.issue_id,
                    c.at AS start_time,
                    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
                    c.to_val AS status
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        # Add time window filters
        if window_start:
            query += " AND i.updated_at >= %s"
            params.append(window_start)
        
        if window_end:
            query += " AND i.updated_at <= %s"
            params.append(window_end)
        
        query += """
            ),
            blocked_periods AS (
                SELECT 
                    issue_id,
                    start_time,
                    COALESCE(end_time, NOW()) AS end_time
                FROM status_periods
                WHERE status = 'Blocked'
            ),
            total_blocked AS (
                SELECT 
                    SUM(EXTRACT(EPOCH FROM (end_time - start_time)) / 3600) AS total_blocked_hours,
                    COUNT(DISTINCT issue_id) AS blocked_issue_count
                FROM blocked_periods
            ),
            time_span AS (
                SELECT 
                    EXTRACT(EPOCH FROM (
                        COALESCE(%s::timestamp, NOW()) - 
                        COALESCE(%s::timestamp, NOW() - INTERVAL '30 days')
                    )) / (3600 * 24 * 7) AS weeks
            )
            SELECT 
                tb.total_blocked_hours,
                tb.blocked_issue_count,
                ts.weeks,
                CASE 
                    WHEN ts.weeks > 0 THEN tb.total_blocked_hours / ts.weeks
                    ELSE tb.total_blocked_hours
                END AS blocked_hours_per_week
            FROM total_blocked tb, time_span ts
        """
        
        # Add window parameters for time span calculation
        params.extend([window_end, window_start])
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            if not results or results[0]['total_blocked_hours'] is None:
                logger.info("No blocked time data found")
                return None
            
            row = results[0]
            blocked_hours_per_week = float(row['blocked_hours_per_week'] or 0)
            total_hours = float(row['total_blocked_hours'] or 0)
            issue_count = int(row['blocked_issue_count'] or 0)
            weeks = float(row['weeks'] or 1)
            
            signal = Signal(
                issue_id=None,  # Aggregate signal
                signal_name=f"{self.name}_per_week",
                value=blocked_hours_per_week,
                metadata={
                    'total_blocked_hours': total_hours,
                    'blocked_issue_count': issue_count,
                    'weeks': weeks,
                    'unit': 'hours_per_week',
                    'aggregation': 'total'
                },
                window_start=window_start,
                window_end=window_end
            )
            
            logger.info(
                f"Computed blocked hours per week: {blocked_hours_per_week:.2f} "
                f"({total_hours:.2f} total hours across {issue_count} issues over {weeks:.1f} weeks)"
            )
            return signal
            
        except Exception as e:
            logger.error(f"Error computing blocked hours per week: {e}", exc_info=True)
            raise
    
    def get_currently_blocked_issues(
        self,
        project: Optional[str] = None
    ) -> List[dict]:
        """
        Get list of currently blocked issues with their blocked duration.
        
        Args:
            project: Optional project key to filter by
        
        Returns:
            List of dicts with issue_id, blocked_since, and blocked_hours
        """
        logger.info(f"Getting currently blocked issues: project={project}")
        
        # Build SQL query
        query = """
            WITH latest_status AS (
                SELECT DISTINCT ON (c.issue_id)
                    c.issue_id,
                    c.to_val AS current_status,
                    c.at AS status_changed_at
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
        """
        
        params = []
        
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
                ORDER BY c.issue_id, c.at DESC
            )
            SELECT 
                ls.issue_id,
                i.summary,
                i.assignee_name,
                ls.status_changed_at AS blocked_since,
                EXTRACT(EPOCH FROM (NOW() - ls.status_changed_at)) / 3600 AS blocked_hours
            FROM latest_status ls
            INNER JOIN issues i ON ls.issue_id = i.issue_id
            WHERE ls.current_status = 'Blocked'
            ORDER BY blocked_hours DESC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Found {len(results)} currently blocked issues")
            return results
            
        except Exception as e:
            logger.error(f"Error getting currently blocked issues: {e}", exc_info=True)
            raise
