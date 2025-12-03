"""
Base classes for signal computation.

This module defines the abstract base class for all signal computers
and common signal data structures.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel


class Signal(BaseModel):
    """
    Represents a computed signal/metric.
    
    Attributes:
        issue_id: Optional issue ID (None for aggregate signals)
        signal_name: Name of the signal (e.g., 'cycle_time', 'reopen_rate')
        value: Numeric value of the signal
        metadata: Optional additional metadata as JSON
        window_start: Optional start of time window for the signal
        window_end: Optional end of time window for the signal
    """
    issue_id: Optional[str] = None
    signal_name: str
    value: float
    metadata: Optional[Dict[str, Any]] = None
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None


class SignalComputer(ABC):
    """
    Abstract base class for signal computers.
    
    Each signal computer implements the logic to compute a specific
    metric from the normalized JIRA data stored in the analytics database.
    """
    
    def __init__(self, db):
        """
        Initialize the signal computer.
        
        Args:
            db: DatabaseConnection instance for querying data
        """
        self.db = db
    
    @property
    @abstractmethod
    def name(self) -> str:
        """
        Return the name of this signal computer.
        
        Returns:
            Signal name (e.g., 'cycle_time', 'blocked_time')
        """
        pass
    
    @abstractmethod
    def compute(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        **kwargs
    ) -> List[Signal]:
        """
        Compute the signal for the given parameters.
        
        Args:
            project: Optional project key to filter by
            window_start: Optional start of time window
            window_end: Optional end of time window
            **kwargs: Additional signal-specific parameters
        
        Returns:
            List of Signal objects
        """
        pass
