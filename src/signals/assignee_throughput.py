"""
Assignee Throughput Signal Computer.

Computes the number of resolved issues per assignee within a time window.
"""

import logging
from typing import List, Optional, Literal
from datetime import datetime, timedelta

from .base import SignalComputer, Signal

logger = logging.getLogger(__name__)


class AssigneeThroughputComputer(SignalComputer):
    """
    Computes assignee throughput.
    
    Throughput is the count of resolved issues per assignee within
    a time window, optionally grouped by sprint or calendar week.
    
    Requirements: 11.1, 11.2, 11.3, 11.4
    """
    
    @property
    def name(self) -> str:
        """Return the signal name."""
        return "assignee_throughput"
    
    def compute(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        group_by: Optional[Literal['sprint', 'week', 'none']] = 'none',
        **kwargs
    ) -> List[Signal]:
        """
        Compute assignee throughput.
        
        This method:
        1. Counts resolved issues per assignee in time window
        2. Groups by assignee_id and assignee_name
        3. Optionally groups by sprint or calendar week
        4. Stores assignee identifier, count, and time window
        
        Args:
            project: Optional project key to filter by
            window_start: Start of time window (default: 14 days ago)
            window_end: End of time window (default: now)
            group_by: Grouping method: 'sprint', 'week', or 'none' (default: 'none')
        
        Returns:
            List of Signal objects with throughput counts
        
        Requirements: 11.1, 11.2, 11.3, 11.4
        """
        # Set default time window if not provided
        if window_end is None:
            window_end = datetime.now()
        if window_start is None:
            window_start = window_end - timedelta(days=14)
        
        logger.info(
            f"Computing assignee throughput: project={project}, "
            f"window_start={window_start}, window_end={window_end}, "
            f"group_by={group_by}"
        )
        
        # Build SQL query based on grouping
        if group_by == 'sprint':
            return self._compute_by_sprint(project, window_start, window_end)
        elif group_by == 'week':
            return self._compute_by_week(project, window_start, window_end)
        else:
            return self._compute_overall(project, window_start, window_end)
    
    def _compute_overall(
        self,
        project: Optional[str],
        window_start: datetime,
        window_end: datetime
    ) -> List[Signal]:
        """Compute throughput without additional grouping."""
        
        # Build SQL query
        query = """
            SELECT 
                i.assignee_id,
                i.assignee_name,
                COUNT(*) AS resolved_count
            FROM issues i
            INNER JOIN changelogs c ON i.issue_id = c.issue_id
            WHERE c.field = 'status'
              AND c.to_val IN ('Done', 'Resolved', 'Closed')
              AND c.at >= %s
              AND c.at <= %s
              AND i.assignee_id IS NOT NULL
        """
        
        params = [window_start, window_end]
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            GROUP BY i.assignee_id, i.assignee_name
            ORDER BY resolved_count DESC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Computed throughput for {len(results)} assignees")
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                signal = Signal(
                    issue_id=None,
                    signal_name=self.name,
                    value=float(row['resolved_count']),
                    metadata={
                        'assignee_id': row['assignee_id'],
                        'assignee_name': row['assignee_name'],
                        'unit': 'count',
                        'aggregation': 'count',
                        'group_by': 'none'
                    },
                    window_start=window_start,
                    window_end=window_end
                )
                signals.append(signal)
            
            return signals
            
        except Exception as e:
            logger.error(f"Error computing assignee throughput: {e}", exc_info=True)
            raise
    
    def _compute_by_week(
        self,
        project: Optional[str],
        window_start: datetime,
        window_end: datetime
    ) -> List[Signal]:
        """Compute throughput grouped by calendar week."""
        
        # Build SQL query
        query = """
            SELECT 
                i.assignee_id,
                i.assignee_name,
                DATE_TRUNC('week', c.at) AS week_start,
                COUNT(*) AS resolved_count
            FROM issues i
            INNER JOIN changelogs c ON i.issue_id = c.issue_id
            WHERE c.field = 'status'
              AND c.to_val IN ('Done', 'Resolved', 'Closed')
              AND c.at >= %s
              AND c.at <= %s
              AND i.assignee_id IS NOT NULL
        """
        
        params = [window_start, window_end]
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            GROUP BY i.assignee_id, i.assignee_name, DATE_TRUNC('week', c.at)
            ORDER BY week_start DESC, resolved_count DESC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(
                f"Computed throughput for {len(results)} assignee-week combinations"
            )
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                week_start = row['week_start']
                week_end = week_start + timedelta(days=7)
                
                signal = Signal(
                    issue_id=None,
                    signal_name=f"{self.name}_by_week",
                    value=float(row['resolved_count']),
                    metadata={
                        'assignee_id': row['assignee_id'],
                        'assignee_name': row['assignee_name'],
                        'unit': 'count',
                        'aggregation': 'count',
                        'group_by': 'week'
                    },
                    window_start=week_start,
                    window_end=week_end
                )
                signals.append(signal)
            
            return signals
            
        except Exception as e:
            logger.error(f"Error computing throughput by week: {e}", exc_info=True)
            raise
    
    def _compute_by_sprint(
        self,
        project: Optional[str],
        window_start: datetime,
        window_end: datetime
    ) -> List[Signal]:
        """Compute throughput grouped by sprint."""
        
        # Build SQL query
        query = """
            SELECT 
                i.assignee_id,
                i.assignee_name,
                ish.sprint_id,
                s.name AS sprint_name,
                COUNT(DISTINCT i.issue_id) AS resolved_count
            FROM issues i
            INNER JOIN changelogs c ON i.issue_id = c.issue_id
            INNER JOIN issue_sprint_history ish ON i.issue_id = ish.issue_id
            LEFT JOIN sprints s ON ish.sprint_id = s.sprint_id
            WHERE c.field = 'status'
              AND c.to_val IN ('Done', 'Resolved', 'Closed')
              AND c.at >= %s
              AND c.at <= %s
              AND i.assignee_id IS NOT NULL
        """
        
        params = [window_start, window_end]
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            GROUP BY i.assignee_id, i.assignee_name, ish.sprint_id, s.name
            ORDER BY ish.sprint_id DESC, resolved_count DESC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(
                f"Computed throughput for {len(results)} assignee-sprint combinations"
            )
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                signal = Signal(
                    issue_id=None,
                    signal_name=f"{self.name}_by_sprint",
                    value=float(row['resolved_count']),
                    metadata={
                        'assignee_id': row['assignee_id'],
                        'assignee_name': row['assignee_name'],
                        'sprint_id': row['sprint_id'],
                        'sprint_name': row['sprint_name'],
                        'unit': 'count',
                        'aggregation': 'count',
                        'group_by': 'sprint'
                    },
                    window_start=window_start,
                    window_end=window_end
                )
                signals.append(signal)
            
            return signals
            
        except Exception as e:
            logger.error(f"Error computing throughput by sprint: {e}", exc_info=True)
            raise
    
    def get_top_performers(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        limit: int = 10
    ) -> List[dict]:
        """
        Get top N performers by throughput.
        
        Args:
            project: Optional project key to filter by
            window_start: Start of time window (default: 14 days ago)
            window_end: End of time window (default: now)
            limit: Maximum number of assignees to return (default: 10)
        
        Returns:
            List of dicts with assignee details and throughput
        """
        # Set default time window if not provided
        if window_end is None:
            window_end = datetime.now()
        if window_start is None:
            window_start = window_end - timedelta(days=14)
        
        logger.info(
            f"Getting top {limit} performers: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query
        query = """
            SELECT 
                i.assignee_id,
                i.assignee_name,
                COUNT(*) AS resolved_count,
                ARRAY_AGG(DISTINCT i.type) AS issue_types
            FROM issues i
            INNER JOIN changelogs c ON i.issue_id = c.issue_id
            WHERE c.field = 'status'
              AND c.to_val IN ('Done', 'Resolved', 'Closed')
              AND c.at >= %s
              AND c.at <= %s
              AND i.assignee_id IS NOT NULL
        """
        
        params = [window_start, window_end]
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            GROUP BY i.assignee_id, i.assignee_name
            ORDER BY resolved_count DESC
            LIMIT %s
        """
        
        params.append(limit)
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Retrieved top {len(results)} performers")
            return results
            
        except Exception as e:
            logger.error(f"Error getting top performers: {e}", exc_info=True)
            raise
