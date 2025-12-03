# Dashboard Query Layer

The dashboard query layer provides a high-level API for retrieving aggregated metrics and KPIs for dashboard visualization.

## Overview

The `DashboardQueries` class aggregates data from multiple signal computers and provides convenient methods for common dashboard queries with built-in caching and timeout handling.

## Features

- **Top-Row Metrics**: Untriaged count, average cycle time, blocked hours/week, reopen rate
- **Per-Assignee Metrics**: Throughput and stalled ticket counts by assignee
- **Risk Metrics**: Blocked issues and longest-blocked issues
- **Sprint Summary**: Comprehensive metrics for a specific sprint
- **Filtering**: Support for filtering by project, sprint, and assignee
- **Caching**: In-memory cache with configurable TTL to reduce database load
- **Timeout Handling**: Query timeout with fallback to cached data

## Usage

### Basic Example

```python
from src.storage.db import get_db
from src.dashboard.queries import DashboardQueries

# Initialize
db = get_db()
dashboard = DashboardQueries(
    db=db,
    query_timeout=30.0,  # 30 second timeout
    cache_ttl=300        # 5 minute cache TTL
)

# Get top-row metrics
metrics = dashboard.get_top_row_metrics(
    project='MYPROJECT',
    window_days=30
)

print(f"Untriaged: {metrics['untriaged_count']}")
print(f"Avg Cycle Time: {metrics['avg_cycle_time_hours']:.2f} hours")
print(f"Blocked Hours/Week: {metrics['blocked_hours_per_week']:.2f}")
print(f"Reopen Rate: {metrics['reopen_rate_pct']:.2f}%")
```

### Per-Assignee Metrics

```python
# Get throughput and stalled tickets by assignee
per_assignee = dashboard.get_per_assignee_metrics(
    project='MYPROJECT',
    throughput_window_days=14,
    stalled_days_threshold=7
)

for assignee in per_assignee:
    print(f"{assignee['assignee_name']}: "
          f"Throughput={assignee['throughput']}, "
          f"Stalled={assignee['stalled_count']}")
```

### Risk Metrics

```python
# Get blocked issues and longest-blocked issues
risk = dashboard.get_risk_metrics(
    project='MYPROJECT',
    limit=10
)

print(f"Blocked Issues: {risk['blocked_issues_count']}")
for issue in risk['longest_blocked']:
    print(f"{issue['issue_id']}: {issue['total_blocked_days']:.1f} days")
```

### Sprint Summary

```python
# Get comprehensive sprint metrics
summary = dashboard.get_sprint_summary(
    sprint_id=123,
    project='MYPROJECT'
)

print(f"Sprint: {summary['sprint_info']['name']}")
print(f"Total Issues: {summary['total_issues']}")
print(f"Status Breakdown: {summary['status_counts']}")
```

### Filtering

All metric methods support filtering by project, sprint, and/or assignee:

```python
# Filter by sprint
metrics = dashboard.get_top_row_metrics(
    project='MYPROJECT',
    sprint_id=123,
    window_days=30
)

# Filter by assignee
metrics = dashboard.get_top_row_metrics(
    project='MYPROJECT',
    assignee_id='user123',
    window_days=30
)

# Combine filters
metrics = dashboard.get_top_row_metrics(
    project='MYPROJECT',
    sprint_id=123,
    assignee_id='user123',
    window_days=30
)
```

## API Reference

### DashboardQueries

#### Constructor

```python
DashboardQueries(
    db: Optional[DatabaseConnection] = None,
    query_timeout: float = 30.0,
    cache_ttl: int = 300
)
```

- `db`: Database connection (uses global instance if None)
- `query_timeout`: Query timeout in seconds (default: 30.0)
- `cache_ttl`: Cache time-to-live in seconds (default: 300)

#### Methods

##### get_top_row_metrics

```python
get_top_row_metrics(
    project: Optional[str] = None,
    sprint_id: Optional[int] = None,
    assignee_id: Optional[str] = None,
    window_days: int = 30
) -> Dict[str, Any]
```

Returns:
- `untriaged_count`: Number of untriaged issues
- `avg_cycle_time_hours`: Average cycle time in hours
- `blocked_hours_per_week`: Average blocked hours per week
- `reopen_rate_pct`: Reopen rate percentage
- `window_start`: Start of time window
- `window_end`: End of time window
- `filters`: Applied filters

**Requirements**: 15.1, 15.4, 15.5

##### get_per_assignee_metrics

```python
get_per_assignee_metrics(
    project: Optional[str] = None,
    sprint_id: Optional[int] = None,
    throughput_window_days: int = 14,
    stalled_days_threshold: int = 7
) -> List[Dict[str, Any]]
```

Returns list of dictionaries with:
- `assignee_id`: Assignee ID
- `assignee_name`: Assignee display name
- `throughput`: Number of resolved issues
- `stalled_count`: Number of stalled tickets

**Requirements**: 15.2, 15.4, 15.5

##### get_risk_metrics

```python
get_risk_metrics(
    project: Optional[str] = None,
    sprint_id: Optional[int] = None,
    assignee_id: Optional[str] = None,
    limit: int = 10
) -> Dict[str, Any]
```

Returns:
- `blocked_issues_count`: Number of blocked issues
- `blocked_issues`: List of blocked issue details
- `longest_blocked`: List of longest-blocked issues
- `filters`: Applied filters

**Requirements**: 15.3, 15.4, 15.5

##### get_sprint_summary

```python
get_sprint_summary(
    sprint_id: int,
    project: Optional[str] = None
) -> Dict[str, Any]
```

Returns:
- `sprint_info`: Sprint details (name, dates, state, goal)
- `status_counts`: Issue counts by status
- `total_issues`: Total number of issues
- `top_row_metrics`: Top-row metrics for the sprint
- `per_assignee_metrics`: Per-assignee metrics for the sprint
- `risk_metrics`: Risk metrics for the sprint

##### clear_cache

```python
clear_cache() -> None
```

Clears all cached data.

## Caching

The dashboard query layer uses an in-memory cache to reduce database load:

- Cache keys are generated from method name and parameters
- Cache entries expire after `cache_ttl` seconds
- Cache can be manually cleared with `clear_cache()`
- On query timeout, stale cache data is returned if available

## Error Handling

- **QueryTimeoutError**: Raised when a query exceeds the timeout threshold
  - If cached data exists (even if expired), it will be returned instead
  - Otherwise, the exception is propagated
- **Database Errors**: Logged and propagated to caller
- **Missing Data**: Returns default values (0, empty lists, etc.)

## Performance Considerations

1. **Use Caching**: The default 5-minute cache TTL is suitable for most dashboards
2. **Adjust Timeout**: Increase `query_timeout` for complex queries or slow databases
3. **Filter Early**: Apply project/sprint/assignee filters to reduce query scope
4. **Limit Results**: Use the `limit` parameter for risk metrics to control result size

## Example Demo

See `examples/dashboard_demo.py` for a complete demonstration of all dashboard query features.

## Requirements

This module implements the following requirements:
- 15.1: Top-row metrics display
- 15.2: Per-assignee metrics display
- 15.3: Risk metrics display
- 15.4: Sprint filtering
- 15.5: Assignee filtering
