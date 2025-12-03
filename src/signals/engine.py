"""
Signals Engine Orchestration.

Coordinates the execution of all signal computers and manages
signal computation scheduling.
"""

import logging
import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime

from .base import Signal, SignalComputer
from .cycle_time import CycleTimeComputer
from .blocked_time import BlockedTimeComputer
from .stalled_tickets import StalledTicketsComputer
from .reopen_rate import ReopenRateComputer
from .assignee_throughput import AssigneeThroughputComputer
from .untriaged_backlog import UntriagedBacklogComputer
from src.storage.analytics_store import AnalyticsStore

logger = logging.getLogger(__name__)


class SignalsEngine:
    """
    Orchestrates signal computation across all signal computers.
    
    The engine:
    - Manages all signal computer instances
    - Executes signal computations on-demand or on schedule
    - Handles errors for individual signal failures
    - Persists computed signals to the analytics store
    - Provides scheduling support for periodic computation
    
    Requirements: 7.5
    """
    
    def __init__(
        self,
        db=None,
        analytics_store: Optional[AnalyticsStore] = None
    ):
        """
        Initialize the signals engine.
        
        Args:
            db: DatabaseConnection instance (creates new if None)
            analytics_store: Optional AnalyticsStore instance (creates new if None)
        """
        # Initialize database and store
        if db is None:
            from src.storage.db import get_db
            db = get_db()
        
        self.db = db
        self.analytics_store = analytics_store or AnalyticsStore(db=db)
        
        # Initialize all signal computers
        self.computers: Dict[str, SignalComputer] = {
            'cycle_time': CycleTimeComputer(db),
            'blocked_time': BlockedTimeComputer(db),
            'stalled_tickets': StalledTicketsComputer(db),
            'reopen_rate': ReopenRateComputer(db),
            'assignee_throughput': AssigneeThroughputComputer(db),
            'untriaged_backlog': UntriagedBacklogComputer(db),
        }
        
        logger.info(
            f"Signals engine initialized with {len(self.computers)} signal computers"
        )
        
        # Scheduling state
        self._scheduler_task: Optional[asyncio.Task] = None
        self._stop_scheduler = False
    
    async def run_all(
        self,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        persist: bool = True
    ) -> Dict[str, Any]:
        """
        Run all signal computations.
        
        This method:
        1. Executes all signal computers
        2. Handles errors for individual signal failures
        3. Logs computation results and errors
        4. Optionally persists signals to analytics store
        
        Args:
            project: Optional project key to filter by
            window_start: Optional start of time window
            window_end: Optional end of time window
            persist: Whether to persist signals to database (default: True)
        
        Returns:
            Dictionary with computation results and statistics
        
        Requirements: 7.5
        """
        logger.info(
            f"Running all signal computations: project={project}, "
            f"window_start={window_start}, window_end={window_end}, "
            f"persist={persist}"
        )
        
        start_time = datetime.now()
        
        results = {
            'start_time': start_time,
            'project': project,
            'window_start': window_start,
            'window_end': window_end,
            'signals': {},
            'errors': {},
            'total_signals_computed': 0,
            'total_errors': 0
        }
        
        # Run each signal computer
        for computer_name, computer in self.computers.items():
            try:
                logger.info(f"Computing {computer_name}...")
                
                # Compute signals
                signals = computer.compute(
                    project=project,
                    window_start=window_start,
                    window_end=window_end
                )
                
                # Store results
                results['signals'][computer_name] = {
                    'count': len(signals),
                    'signals': signals
                }
                results['total_signals_computed'] += len(signals)
                
                # Persist to database if requested
                if persist and signals:
                    try:
                        self._persist_signals(signals)
                        logger.info(
                            f"Persisted {len(signals)} {computer_name} signals"
                        )
                    except Exception as e:
                        error_msg = f"Failed to persist {computer_name} signals: {e}"
                        logger.error(error_msg, exc_info=True)
                        results['errors'][f"{computer_name}_persist"] = error_msg
                        results['total_errors'] += 1
                
                logger.info(
                    f"Computed {len(signals)} {computer_name} signals"
                )
                
            except Exception as e:
                error_msg = f"Error computing {computer_name}: {e}"
                logger.error(error_msg, exc_info=True)
                results['errors'][computer_name] = error_msg
                results['total_errors'] += 1
        
        # Calculate duration
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        results['end_time'] = end_time
        results['duration_seconds'] = duration
        
        logger.info(
            f"Signal computation complete: "
            f"{results['total_signals_computed']} signals computed, "
            f"{results['total_errors']} errors, "
            f"duration: {duration:.2f}s"
        )
        
        return results
    
    def _persist_signals(self, signals: List[Signal]) -> None:
        """
        Persist signals to the analytics store.
        
        Args:
            signals: List of Signal objects to persist
        """
        # Convert Signal objects to dicts for storage
        signal_dicts = []
        for signal in signals:
            signal_dict = {
                'issue_id': signal.issue_id,
                'signal_name': signal.signal_name,
                'value': signal.value,
                'metadata': signal.metadata,
                'window_start': signal.window_start,
                'window_end': signal.window_end
            }
            signal_dicts.append(signal_dict)
        
        # Insert signals
        self.analytics_store.insert_signals(signal_dicts)
    
    async def run_single(
        self,
        signal_name: str,
        project: Optional[str] = None,
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None,
        persist: bool = True,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Run a single signal computation.
        
        Args:
            signal_name: Name of the signal computer to run
            project: Optional project key to filter by
            window_start: Optional start of time window
            window_end: Optional end of time window
            persist: Whether to persist signals to database (default: True)
            **kwargs: Additional signal-specific parameters
        
        Returns:
            Dictionary with computation results
        """
        logger.info(f"Running {signal_name} signal computation")
        
        # Get the signal computer
        computer = self.computers.get(signal_name)
        if not computer:
            raise ValueError(
                f"Unknown signal computer: {signal_name}. "
                f"Available: {list(self.computers.keys())}"
            )
        
        start_time = datetime.now()
        
        try:
            # Compute signals
            signals = computer.compute(
                project=project,
                window_start=window_start,
                window_end=window_end,
                **kwargs
            )
            
            # Persist to database if requested
            if persist and signals:
                self._persist_signals(signals)
                logger.info(f"Persisted {len(signals)} {signal_name} signals")
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            result = {
                'signal_name': signal_name,
                'count': len(signals),
                'signals': signals,
                'duration_seconds': duration,
                'success': True
            }
            
            logger.info(
                f"Computed {len(signals)} {signal_name} signals "
                f"in {duration:.2f}s"
            )
            
            return result
            
        except Exception as e:
            error_msg = f"Error computing {signal_name}: {e}"
            logger.error(error_msg, exc_info=True)
            
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            return {
                'signal_name': signal_name,
                'count': 0,
                'signals': [],
                'duration_seconds': duration,
                'success': False,
                'error': error_msg
            }
    
    async def start_periodic_computation(
        self,
        interval_minutes: int = 60,
        project: Optional[str] = None
    ) -> None:
        """
        Start periodic signal computation.
        
        Runs all signal computations at the specified interval.
        This method runs indefinitely until stop_periodic_computation() is called.
        
        Args:
            interval_minutes: Interval between computations in minutes (default: 60)
            project: Optional project key to filter by
        """
        logger.info(
            f"Starting periodic signal computation with interval: "
            f"{interval_minutes} minutes"
        )
        
        self._stop_scheduler = False
        
        while not self._stop_scheduler:
            try:
                # Run all signal computations
                await self.run_all(project=project)
                
                # Wait for the configured interval
                logger.info(
                    f"Waiting {interval_minutes} minutes until next computation..."
                )
                await asyncio.sleep(interval_minutes * 60)
                
            except asyncio.CancelledError:
                logger.info("Periodic computation cancelled")
                break
            except Exception as e:
                logger.error(
                    f"Error in periodic computation: {e}",
                    exc_info=True
                )
                # Wait before retrying to avoid tight error loop
                await asyncio.sleep(60)
    
    def start_periodic_computation_background(
        self,
        interval_minutes: int = 60,
        project: Optional[str] = None
    ) -> asyncio.Task:
        """
        Start periodic computation as a background task.
        
        Args:
            interval_minutes: Interval between computations in minutes (default: 60)
            project: Optional project key to filter by
        
        Returns:
            asyncio.Task: The background computation task
        """
        if self._scheduler_task and not self._scheduler_task.done():
            logger.warning("Periodic computation is already running")
            return self._scheduler_task
        
        self._scheduler_task = asyncio.create_task(
            self.start_periodic_computation(
                interval_minutes=interval_minutes,
                project=project
            )
        )
        logger.info("Started periodic computation as background task")
        return self._scheduler_task
    
    async def stop_periodic_computation(self) -> None:
        """Stop periodic computation gracefully."""
        logger.info("Stopping periodic computation...")
        self._stop_scheduler = True
        
        if self._scheduler_task:
            self._scheduler_task.cancel()
            try:
                await self._scheduler_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Periodic computation stopped")
    
    def get_available_signals(self) -> List[str]:
        """
        Get list of available signal computers.
        
        Returns:
            List of signal computer names
        """
        return list(self.computers.keys())
    
    def get_signal_computer(self, signal_name: str) -> Optional[SignalComputer]:
        """
        Get a specific signal computer by name.
        
        Args:
            signal_name: Name of the signal computer
        
        Returns:
            SignalComputer instance or None if not found
        """
        return self.computers.get(signal_name)
