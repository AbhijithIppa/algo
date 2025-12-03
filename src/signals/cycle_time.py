"""
Cycle Time Signal Computer.

Computes the time from when an issue enters "In Progress" status
to when it is resolved.
"""

import logging
from typing import List, Optional
from datetime import datetime

from .base import SignalComputer, Signal

logger = logging.getLogger(__name__)


class CycleTimeComputer(SignalComputer):
    """
    Computes cycle time for issues.
    
    Cycle time is defined as the duration from when an issue first
    enters "In Progress" status to when it first transitions to a
    resolved status (Done, Resolved, or Closed).
    
    Requirements: 7.1, 7.2, 7.3, 7.4, 7.5
    """
    
    @property
    def name(self) -> str:
        """Return the signal name."""
        return "cycle_time"
    
    def compute(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        **kwargs
    ) -> List[Signal]:
        """
        Compute cycle time for issues.
        
        This method:
        1. Queries changelogs for status transitions
        2. Finds first "In Progress" transition (start time)
        3. Finds first resolved transition (end time)
        4. Calculates duration in hours
        5. Returns null for unresolved issues
        
        Args:
            project: Optional project key to filter by
            window_start: Optional start of time window (filters by issue updated_at)
            window_end: Optional end of time window (filters by issue updated_at)
        
        Returns:
            List of Signal objects with cycle time in hours
        
        Requirements: 7.1, 7.2, 7.3, 7.4
        """
        logger.info(
            f"Computing cycle time: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query to compute cycle time
        query = """
            WITH status_changes AS (
                SELECT 
                    c.issue_id,
                    MIN(CASE 
                        WHEN c.field = 'status' 
                        AND c.to_val = 'In Progress' 
                        THEN c.at 
                    END) AS started_at,
                    MIN(CASE 
                        WHEN c.field = 'status' 
                        AND c.to_val IN ('Done', 'Resolved', 'Closed') 
                        THEN c.at 
                    END) AS done_at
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
                GROUP BY c.issue_id
            )
            SELECT 
                issue_id,
                started_at,
                done_at,
                EXTRACT(EPOCH FROM (done_at - started_at)) / 3600 AS cycle_hours
            FROM status_changes
            WHERE started_at IS NOT NULL 
              AND done_at IS NOT NULL
              AND done_at > started_at
            ORDER BY issue_id
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Found {len(results)} issues with cycle time data")
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                signal = Signal(
                    issue_id=row['issue_id'],
                    signal_name=self.name,
                    value=float(row['cycle_hours']),
                    metadata={
                        'started_at': row['started_at'].isoformat() if row['started_at'] else None,
                        'done_at': row['done_at'].isoformat() if row['done_at'] else None,
                        'unit': 'hours'
                    },
                    window_start=window_start,
                    window_end=window_end
                )
                signals.append(signal)
            
            logger.info(f"Computed cycle time for {len(signals)} issues")
            return signals
            
        except Exception as e:
            logger.error(f"Error computing cycle time: {e}", exc_info=True)
            raise
    
    def compute_average(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None
    ) -> Optional[Signal]:
        """
        Compute average cycle time across issues.
        
        Args:
            project: Optional project key to filter by
            window_start: Optional start of time window
            window_end: Optional end of time window
        
        Returns:
            Signal object with average cycle time, or None if no data
        """
        logger.info(
            f"Computing average cycle time: project={project}, "
            f"window_start={window_start}, window_end={window_end}"
        )
        
        # Build SQL query to compute average cycle time
        query = """
            WITH status_changes AS (
                SELECT 
                    c.issue_id,
                    MIN(CASE 
                        WHEN c.field = 'status' 
                        AND c.to_val = 'In Progress' 
                        THEN c.at 
                    END) AS started_at,
                    MIN(CASE 
                        WHEN c.field = 'status' 
                        AND c.to_val IN ('Done', 'Resolved', 'Closed') 
                        THEN c.at 
                    END) AS done_at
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
                GROUP BY c.issue_id
            ),
            cycle_times AS (
                SELECT 
                    EXTRACT(EPOCH FROM (done_at - started_at)) / 3600 AS cycle_hours
                FROM status_changes
                WHERE started_at IS NOT NULL 
                  AND done_at IS NOT NULL
                  AND done_at > started_at
            )
            SELECT 
                AVG(cycle_hours) AS avg_cycle_hours,
                COUNT(*) AS issue_count
            FROM cycle_times
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            if not results or results[0]['avg_cycle_hours'] is None:
                logger.info("No cycle time data found")
                return None
            
            row = results[0]
            avg_hours = float(row['avg_cycle_hours'])
            issue_count = int(row['issue_count'])
            
            signal = Signal(
                issue_id=None,  # Aggregate signal
                signal_name=f"{self.name}_avg",
                value=avg_hours,
                metadata={
                    'issue_count': issue_count,
                    'unit': 'hours',
                    'aggregation': 'average'
                },
                window_start=window_start,
                window_end=window_end
            )
            
            logger.info(
                f"Computed average cycle time: {avg_hours:.2f} hours "
                f"across {issue_count} issues"
            )
            return signal
            
        except Exception as e:
            logger.error(f"Error computing average cycle time: {e}", exc_info=True)
            raise
