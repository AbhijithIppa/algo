"""
Stalled Tickets Signal Computer.

Identifies issues that have had no changelog updates for N days
while remaining unresolved.
"""

import logging
import os
from typing import List, Optional
from datetime import datetime

from .base import SignalComputer, Signal

logger = logging.getLogger(__name__)


class StalledTicketsComputer(SignalComputer):
    """
    Identifies stalled tickets.
    
    A stalled ticket is an unresolved issue with no changelog updates
    for more than N days (configurable, default: 7 days).
    
    Requirements: 9.1, 9.2, 9.3, 9.4
    """
    
    def __init__(self, db, stalled_days: Optional[int] = None):
        """
        Initialize the stalled tickets computer.
        
        Args:
            db: DatabaseConnection instance
            stalled_days: Number of days without updates to consider stalled
                         (default: from env var STALLED_DAYS or 7)
        """
        super().__init__(db)
        
        # Get stalled days threshold from parameter, env var, or default
        if stalled_days is not None:
            self.stalled_days = stalled_days
        else:
            self.stalled_days = int(os.getenv('STALLED_DAYS', '7'))
        
        logger.info(f"Stalled tickets threshold: {self.stalled_days} days")
    
    @property
    def name(self) -> str:
        """Return the signal name."""
        return "stalled_tickets"
    
    def compute(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        **kwargs
    ) -> List[Signal]:
        """
        Identify stalled tickets.
        
        This method:
        1. Finds unresolved issues
        2. Checks for issues with no changelog updates for N days
        3. Calculates days since last update
        4. Returns issue_id and days_stalled
        
        Args:
            project: Optional project key to filter by
            window_start: Not used for stalled tickets (always checks current state)
            window_end: Not used for stalled tickets (always checks current state)
        
        Returns:
            List of Signal objects with days_stalled as value
        
        Requirements: 9.1, 9.2, 9.3, 9.4
        """
        logger.info(
            f"Computing stalled tickets: project={project}, "
            f"threshold={self.stalled_days} days"
        )
        
        # Build SQL query to find stalled tickets
        query = """
            SELECT 
                i.issue_id,
                i.summary,
                i.status,
                i.assignee_name,
                i.priority,
                MAX(c.at) AS last_update,
                EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled
            FROM issues i
            LEFT JOIN changelogs c ON i.issue_id = c.issue_id
            WHERE i.resolution IS NULL
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            GROUP BY i.issue_id, i.summary, i.status, i.assignee_name, i.priority
            HAVING MAX(c.at) < NOW() - INTERVAL '%s days'
               OR MAX(c.at) IS NULL
            ORDER BY days_stalled DESC
        """
        
        # Add stalled days threshold to params
        params.append(self.stalled_days)
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Found {len(results)} stalled tickets")
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                # Handle NULL last_update (issue with no changelog)
                days_stalled = float(row['days_stalled']) if row['days_stalled'] is not None else 999.0
                
                signal = Signal(
                    issue_id=row['issue_id'],
                    signal_name=self.name,
                    value=days_stalled,
                    metadata={
                        'summary': row['summary'],
                        'status': row['status'],
                        'assignee_name': row['assignee_name'],
                        'priority': row['priority'],
                        'last_update': row['last_update'].isoformat() if row['last_update'] else None,
                        'unit': 'days',
                        'threshold_days': self.stalled_days
                    },
                    window_start=None,
                    window_end=None
                )
                signals.append(signal)
            
            logger.info(f"Identified {len(signals)} stalled tickets")
            return signals
            
        except Exception as e:
            logger.error(f"Error computing stalled tickets: {e}", exc_info=True)
            raise
    
    def compute_count(
        self,
        project: Optional[str] = None
    ) -> Optional[Signal]:
        """
        Compute total count of stalled tickets.
        
        Args:
            project: Optional project key to filter by
        
        Returns:
            Signal object with count of stalled tickets, or None if no data
        """
        logger.info(
            f"Computing stalled tickets count: project={project}, "
            f"threshold={self.stalled_days} days"
        )
        
        # Build SQL query
        query = """
            SELECT 
                COUNT(*) AS stalled_count,
                AVG(EXTRACT(DAY FROM (NOW() - MAX(c.at)))) AS avg_days_stalled
            FROM issues i
            LEFT JOIN changelogs c ON i.issue_id = c.issue_id
            WHERE i.resolution IS NULL
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            GROUP BY i.issue_id
            HAVING MAX(c.at) < NOW() - INTERVAL '%s days'
               OR MAX(c.at) IS NULL
        """
        
        # Add stalled days threshold
        params.append(self.stalled_days)
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            if not results:
                logger.info("No stalled tickets found")
                return Signal(
                    issue_id=None,
                    signal_name=f"{self.name}_count",
                    value=0.0,
                    metadata={
                        'threshold_days': self.stalled_days,
                        'unit': 'count'
                    }
                )
            
            stalled_count = len(results)
            
            # Calculate average days stalled
            total_days = sum(float(r['avg_days_stalled'] or 0) for r in results)
            avg_days = total_days / stalled_count if stalled_count > 0 else 0
            
            signal = Signal(
                issue_id=None,  # Aggregate signal
                signal_name=f"{self.name}_count",
                value=float(stalled_count),
                metadata={
                    'avg_days_stalled': avg_days,
                    'threshold_days': self.stalled_days,
                    'unit': 'count',
                    'aggregation': 'count'
                }
            )
            
            logger.info(
                f"Stalled tickets count: {stalled_count} "
                f"(avg {avg_days:.1f} days stalled)"
            )
            return signal
            
        except Exception as e:
            logger.error(f"Error computing stalled tickets count: {e}", exc_info=True)
            raise
    
    def get_top_stalled_tickets(
        self,
        project: Optional[str] = None,
        limit: int = 10
    ) -> List[dict]:
        """
        Get top N most stalled tickets.
        
        Args:
            project: Optional project key to filter by
            limit: Maximum number of tickets to return (default: 10)
        
        Returns:
            List of dicts with issue details and days stalled
        """
        logger.info(
            f"Getting top {limit} stalled tickets: project={project}, "
            f"threshold={self.stalled_days} days"
        )
        
        # Build SQL query
        query = """
            SELECT 
                i.issue_id,
                i.summary,
                i.status,
                i.assignee_name,
                i.priority,
                i.created_at,
                MAX(c.at) AS last_update,
                EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled
            FROM issues i
            LEFT JOIN changelogs c ON i.issue_id = c.issue_id
            WHERE i.resolution IS NULL
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        query += """
            GROUP BY i.issue_id, i.summary, i.status, i.assignee_name, i.priority, i.created_at
            HAVING MAX(c.at) < NOW() - INTERVAL '%s days'
               OR MAX(c.at) IS NULL
            ORDER BY days_stalled DESC
            LIMIT %s
        """
        
        # Add parameters
        params.extend([self.stalled_days, limit])
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Retrieved top {len(results)} stalled tickets")
            return results
            
        except Exception as e:
            logger.error(f"Error getting top stalled tickets: {e}", exc_info=True)
            raise
