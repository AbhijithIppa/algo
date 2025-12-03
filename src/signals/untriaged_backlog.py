"""
Untriaged Backlog Signal Computer.

Identifies "To Do" issues missing priority, labels, or estimates.
"""

import logging
from typing import List, Optional
from datetime import datetime

from .base import SignalComputer, Signal

logger = logging.getLogger(__name__)


class UntriagedBacklogComputer(SignalComputer):
    """
    Identifies untriaged backlog items.
    
    An untriaged item is an issue in "To Do" status that is missing
    priority, labels, or story point estimates.
    
    Requirements: 12.1, 12.2, 12.3, 12.4
    """
    
    @property
    def name(self) -> str:
        """Return the signal name."""
        return "untriaged_backlog"
    
    def compute(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        **kwargs
    ) -> List[Signal]:
        """
        Identify untriaged backlog items.
        
        This method:
        1. Finds issues in "To Do" status
        2. Checks for missing priority, labels, or estimates
        3. Counts total untriaged issues
        4. Includes issue_id and missing fields in output
        
        Args:
            project: Optional project key to filter by
            window_start: Not used for untriaged backlog (checks current state)
            window_end: Not used for untriaged backlog (checks current state)
        
        Returns:
            List of Signal objects for each untriaged issue
        
        Requirements: 12.1, 12.2, 12.3, 12.4
        """
        logger.info(f"Computing untriaged backlog: project={project}")
        
        # Build SQL query to find untriaged items
        query = """
            SELECT 
                issue_id,
                summary,
                assignee_name,
                created_at,
                CASE 
                    WHEN priority IS NULL OR priority = '' THEN 1 
                    ELSE 0 
                END AS missing_priority,
                CASE 
                    WHEN labels IS NULL OR ARRAY_LENGTH(labels, 1) IS NULL THEN 1 
                    ELSE 0 
                END AS missing_labels,
                CASE 
                    WHEN raw_json->>'fields'->>'customfield_10016' IS NULL THEN 1
                    ELSE 0
                END AS missing_estimate,
                EXTRACT(DAY FROM (NOW() - created_at)) AS days_in_backlog
            FROM issues
            WHERE status = 'To Do'
              AND (
                  priority IS NULL 
                  OR priority = '' 
                  OR labels IS NULL 
                  OR ARRAY_LENGTH(labels, 1) IS NULL
                  OR raw_json->>'fields'->>'customfield_10016' IS NULL
              )
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND project = %s"
            params.append(project)
        
        query += """
            ORDER BY created_at ASC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Found {len(results)} untriaged backlog items")
            
            # Convert results to Signal objects
            signals = []
            for row in results:
                # Determine which fields are missing
                missing_fields = []
                if row['missing_priority']:
                    missing_fields.append('priority')
                if row['missing_labels']:
                    missing_fields.append('labels')
                if row['missing_estimate']:
                    missing_fields.append('estimate')
                
                signal = Signal(
                    issue_id=row['issue_id'],
                    signal_name=self.name,
                    value=float(len(missing_fields)),  # Number of missing fields
                    metadata={
                        'summary': row['summary'],
                        'assignee_name': row['assignee_name'],
                        'missing_fields': missing_fields,
                        'days_in_backlog': float(row['days_in_backlog']),
                        'unit': 'count',
                        'created_at': row['created_at'].isoformat() if row['created_at'] else None
                    },
                    window_start=None,
                    window_end=None
                )
                signals.append(signal)
            
            logger.info(f"Identified {len(signals)} untriaged backlog items")
            return signals
            
        except Exception as e:
            logger.error(f"Error computing untriaged backlog: {e}", exc_info=True)
            raise
    
    def compute_count(
        self,
        project: Optional[str] = None
    ) -> Optional[Signal]:
        """
        Compute total count of untriaged backlog items.
        
        Args:
            project: Optional project key to filter by
        
        Returns:
            Signal object with count of untriaged items
        """
        logger.info(f"Computing untriaged backlog count: project={project}")
        
        # Build SQL query
        query = """
            SELECT 
                COUNT(*) AS untriaged_count,
                AVG(EXTRACT(DAY FROM (NOW() - created_at))) AS avg_days_in_backlog,
                SUM(CASE WHEN priority IS NULL OR priority = '' THEN 1 ELSE 0 END) AS missing_priority_count,
                SUM(CASE WHEN labels IS NULL OR ARRAY_LENGTH(labels, 1) IS NULL THEN 1 ELSE 0 END) AS missing_labels_count,
                SUM(CASE WHEN raw_json->>'fields'->>'customfield_10016' IS NULL THEN 1 ELSE 0 END) AS missing_estimate_count
            FROM issues
            WHERE status = 'To Do'
              AND (
                  priority IS NULL 
                  OR priority = '' 
                  OR labels IS NULL 
                  OR ARRAY_LENGTH(labels, 1) IS NULL
                  OR raw_json->>'fields'->>'customfield_10016' IS NULL
              )
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND project = %s"
            params.append(project)
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            if not results:
                logger.info("No untriaged backlog items found")
                return Signal(
                    issue_id=None,
                    signal_name=f"{self.name}_count",
                    value=0.0,
                    metadata={
                        'unit': 'count',
                        'aggregation': 'count'
                    }
                )
            
            row = results[0]
            untriaged_count = int(row['untriaged_count'] or 0)
            avg_days = float(row['avg_days_in_backlog'] or 0)
            
            signal = Signal(
                issue_id=None,  # Aggregate signal
                signal_name=f"{self.name}_count",
                value=float(untriaged_count),
                metadata={
                    'avg_days_in_backlog': avg_days,
                    'missing_priority_count': int(row['missing_priority_count'] or 0),
                    'missing_labels_count': int(row['missing_labels_count'] or 0),
                    'missing_estimate_count': int(row['missing_estimate_count'] or 0),
                    'unit': 'count',
                    'aggregation': 'count'
                }
            )
            
            logger.info(
                f"Untriaged backlog count: {untriaged_count} "
                f"(avg {avg_days:.1f} days in backlog)"
            )
            return signal
            
        except Exception as e:
            logger.error(f"Error computing untriaged backlog count: {e}", exc_info=True)
            raise
    
    def get_oldest_untriaged(
        self,
        project: Optional[str] = None,
        limit: int = 10
    ) -> List[dict]:
        """
        Get oldest untriaged backlog items.
        
        Args:
            project: Optional project key to filter by
            limit: Maximum number of items to return (default: 10)
        
        Returns:
            List of dicts with issue details and missing fields
        """
        logger.info(
            f"Getting oldest {limit} untriaged items: project={project}"
        )
        
        # Build SQL query
        query = """
            SELECT 
                issue_id,
                summary,
                assignee_name,
                priority,
                labels,
                created_at,
                EXTRACT(DAY FROM (NOW() - created_at)) AS days_in_backlog,
                CASE 
                    WHEN priority IS NULL OR priority = '' THEN TRUE 
                    ELSE FALSE 
                END AS missing_priority,
                CASE 
                    WHEN labels IS NULL OR ARRAY_LENGTH(labels, 1) IS NULL THEN TRUE 
                    ELSE FALSE 
                END AS missing_labels,
                CASE 
                    WHEN raw_json->>'fields'->>'customfield_10016' IS NULL THEN TRUE
                    ELSE FALSE
                END AS missing_estimate
            FROM issues
            WHERE status = 'To Do'
              AND (
                  priority IS NULL 
                  OR priority = '' 
                  OR labels IS NULL 
                  OR ARRAY_LENGTH(labels, 1) IS NULL
                  OR raw_json->>'fields'->>'customfield_10016' IS NULL
              )
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND project = %s"
            params.append(project)
        
        query += """
            ORDER BY created_at ASC
            LIMIT %s
        """
        
        params.append(limit)
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(f"Retrieved {len(results)} oldest untriaged items")
            return results
            
        except Exception as e:
            logger.error(f"Error getting oldest untriaged items: {e}", exc_info=True)
            raise
    
    def get_by_missing_field(
        self,
        project: Optional[str] = None,
        missing_field: str = 'priority'
    ) -> List[dict]:
        """
        Get untriaged items missing a specific field.
        
        Args:
            project: Optional project key to filter by
            missing_field: Field to check ('priority', 'labels', or 'estimate')
        
        Returns:
            List of dicts with issue details
        """
        logger.info(
            f"Getting untriaged items missing {missing_field}: project={project}"
        )
        
        # Build field-specific condition
        if missing_field == 'priority':
            field_condition = "priority IS NULL OR priority = ''"
        elif missing_field == 'labels':
            field_condition = "labels IS NULL OR ARRAY_LENGTH(labels, 1) IS NULL"
        elif missing_field == 'estimate':
            field_condition = "raw_json->>'fields'->>'customfield_10016' IS NULL"
        else:
            raise ValueError(f"Invalid missing_field: {missing_field}")
        
        # Build SQL query
        query = f"""
            SELECT 
                issue_id,
                summary,
                assignee_name,
                priority,
                labels,
                created_at,
                EXTRACT(DAY FROM (NOW() - created_at)) AS days_in_backlog
            FROM issues
            WHERE status = 'To Do'
              AND ({field_condition})
        """
        
        params = []
        
        # Add project filter
        if project:
            query += " AND project = %s"
            params.append(project)
        
        query += """
            ORDER BY created_at ASC
        """
        
        # Execute query
        try:
            results = self.db.execute_query(query, tuple(params))
            
            logger.info(
                f"Found {len(results)} items missing {missing_field}"
            )
            return results
            
        except Exception as e:
            logger.error(
                f"Error getting items missing {missing_field}: {e}",
                exc_info=True
            )
            raise
