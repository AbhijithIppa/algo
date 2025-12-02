# Design Document

## Overview

The JIRA Analytics PoC is a microservices-based data pipeline that extracts issue data from JIRA, normalizes it into a consistent schema, computes actionable engineering signals, and stores results in both a relational analytics database and a search index for fast querying. The system architecture follows a clear data flow: JIRA API/Webhooks → Connector → Normalization → Signals Engine → Data Sinks (PostgreSQL + OpenSearch) → Dashboard.

The design prioritizes simplicity for the PoC while maintaining extensibility. Key design principles include:
- Idempotent data ingestion to handle duplicate events
- Incremental sync with safety mechanisms (webhooks + delta polling)
- Separation of concerns between ingestion, normalization, signal computation, and presentation
- Batch processing for efficiency with near-real-time capabilities via webhooks

## Architecture

```mermaid
graph LR
    A[JIRA API] -->|REST API| B[JIRA Connector]
    A -->|Webhooks| B
    B -->|Raw JSON| C[Normalization Layer]
    C -->|Normalized Data| D[Analytics Store - PostgreSQL]
    C -->|Normalized Data| E[Search Index - OpenSearch]
    D -->|Issue Data| F[Signals Engine]
    F -->|Computed Signals| D
    D -->|Query| G[Dashboard - Metabase/Kibana]
    E -->|Search| G
    
    style B fill:#e1f5ff
    style C fill:#fff4e1
    style F fill:#ffe1f5
    style D fill:#e1ffe1
    style E fill:#e1ffe1
    style G fill:#f5e1ff
```

### Component Responsibilities

**JIRA Connector**
- Authenticates with JIRA using OAuth 2.0 or API tokens
- Performs initial backfill via paginated search API
- Registers and handles webhook events for real-time updates
- Executes periodic delta polling for missed events
- Implements rate limiting, retry logic, and error handling
- Emits raw JIRA JSON to normalization layer

**Normalization Layer**
- Transforms raw JIRA responses into consistent schema
- Extracts issues, changelogs, comments, sprint history, and links
- Handles field mapping and type conversions
- Produces normalized JSON documents for storage

**Analytics Store (PostgreSQL)**
- Stores normalized data in relational tables (issues, changelogs, comments, sprints, signals)
- Provides ACID guarantees for data consistency
- Supports efficient queries for signal computation
- Stores both normalized fields and raw JSON for flexibility

**Signals Engine**
- Computes higher-order metrics from normalized data
- Implements signal calculations: cycle time, blocked time, stalled tickets, reopen rate, throughput, untriaged count
- Runs on-demand or scheduled basis
- Writes computed signals back to Analytics Store

**Search Index (OpenSearch)**
- Indexes normalized issue data for full-text search
- Enables fast filtering by project, status, assignee, sprint, labels
- Supports dashboard queries with low latency

**Dashboard (Metabase/Kibana)**
- Visualizes KPIs and signals
- Provides filtering by sprint, assignee, time window
- Displays top-row metrics, per-assignee metrics, and risk indicators

## Components and Interfaces

### JIRA Connector Service

**Configuration**
```python
from pydantic import BaseModel
from typing import Optional, List, Literal

class Credentials(BaseModel):
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    api_token: Optional[str] = None

class ConnectorConfig(BaseModel):
    jira_base_url: str
    auth_type: Literal['oauth2', 'api_token']
    credentials: Credentials
    projects: List[str]
    webhook_secret: str
    poll_interval_minutes: int
    batch_size: int
    max_retries: int
```

**API Endpoints**
- `POST /webhook` - Receives JIRA webhook events
- `POST /backfill` - Triggers manual backfill for specified projects
- `GET /status` - Returns connector health and sync status
- `GET /checkpoint` - Returns current sync checkpoint timestamp

**Key Methods**
- `backfillProject(projectKey: string)` - Performs initial data load
- `handleWebhook(event: WebhookEvent)` - Processes incoming webhook
- `deltaPoll()` - Executes incremental sync
- `fetchIssueWithChangelog(issueKey: string)` - Retrieves full issue data
- `rateLimitedRequest(url: string, options: RequestOptions)` - Wraps API calls with rate limiting

### Normalization Layer

**Normalized Issue Schema**
```python
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class User(BaseModel):
    id: str
    display_name: str
    email: Optional[str] = None

class ChangelogEntry(BaseModel):
    at: datetime
    field: str
    from_val: Optional[str] = None
    to_val: Optional[str] = None
    by: str  # user ID

class Comment(BaseModel):
    id: str
    author: str  # user ID
    created: datetime
    body: str

class SprintEntry(BaseModel):
    sprint_id: int
    entered_at: datetime
    left_at: Optional[datetime] = None

class Version(BaseModel):
    name: str
    released: bool
    release_date: Optional[str] = None

class IssueLink(BaseModel):
    type: str  # 'blocks', 'is_blocked_by', 'relates_to'
    issue_key: str

class NormalizedIssue(BaseModel):
    issue_id: str
    project: str
    type: str
    summary: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime
    reporter: User
    assignee: Optional[User] = None
    labels: List[str]
    components: List[str]
    priority: str
    resolution: Optional[str] = None
    changelog: List[ChangelogEntry]
    comments: List[Comment]
    sprint_history: List[SprintEntry]
    fix_versions: List[Version]
    issue_links: List[IssueLink]
    raw_json: dict  # Original JIRA response
```

**Transformation Functions**
- `normalize_issue(raw_jira_issue: dict) -> NormalizedIssue`
- `extract_changelog(raw_changelog: dict) -> List[ChangelogEntry]`
- `extract_comments(raw_comments: dict) -> List[Comment]`
- `extract_sprint_history(raw_changelog: dict) -> List[SprintEntry]`

### Analytics Store Schema

**Tables**

```sql
-- Issues table
CREATE TABLE issues (
  issue_id VARCHAR(50) PRIMARY KEY,
  project VARCHAR(20) NOT NULL,
  type VARCHAR(50),
  summary TEXT,
  description TEXT,
  status VARCHAR(50),
  created_at TIMESTAMP NOT NULL,
  updated_at TIMESTAMP NOT NULL,
  reporter_id VARCHAR(50),
  reporter_name VARCHAR(255),
  assignee_id VARCHAR(50),
  assignee_name VARCHAR(255),
  priority VARCHAR(50),
  resolution VARCHAR(50),
  labels TEXT[], -- PostgreSQL array
  components TEXT[],
  raw_json JSONB,
  INDEX idx_project (project),
  INDEX idx_status (status),
  INDEX idx_assignee (assignee_id),
  INDEX idx_updated (updated_at)
);

-- Changelogs table
CREATE TABLE changelogs (
  id SERIAL PRIMARY KEY,
  issue_id VARCHAR(50) NOT NULL REFERENCES issues(issue_id),
  at TIMESTAMP NOT NULL,
  field VARCHAR(100) NOT NULL,
  from_val TEXT,
  to_val TEXT,
  by_user_id VARCHAR(50),
  by_user_name VARCHAR(255),
  INDEX idx_issue_id (issue_id),
  INDEX idx_at (at),
  INDEX idx_field (field),
  UNIQUE (issue_id, at, field, from_val, to_val)
);

-- Comments table
CREATE TABLE comments (
  id VARCHAR(50) PRIMARY KEY,
  issue_id VARCHAR(50) NOT NULL REFERENCES issues(issue_id),
  author_id VARCHAR(50),
  author_name VARCHAR(255),
  created_at TIMESTAMP NOT NULL,
  body TEXT,
  INDEX idx_issue_id (issue_id),
  INDEX idx_created (created_at)
);

-- Sprints table
CREATE TABLE sprints (
  sprint_id INTEGER PRIMARY KEY,
  name VARCHAR(255),
  start_date TIMESTAMP,
  end_date TIMESTAMP
);

-- Sprint history (many-to-many)
CREATE TABLE issue_sprint_history (
  id SERIAL PRIMARY KEY,
  issue_id VARCHAR(50) NOT NULL REFERENCES issues(issue_id),
  sprint_id INTEGER NOT NULL REFERENCES sprints(sprint_id),
  entered_at TIMESTAMP NOT NULL,
  left_at TIMESTAMP,
  INDEX idx_issue_id (issue_id),
  INDEX idx_sprint_id (sprint_id)
);

-- Signals table
CREATE TABLE signals (
  id SERIAL PRIMARY KEY,
  issue_id VARCHAR(50) REFERENCES issues(issue_id),
  signal_name VARCHAR(100) NOT NULL,
  value NUMERIC,
  metadata JSONB,
  window_start TIMESTAMP,
  window_end TIMESTAMP,
  computed_at TIMESTAMP DEFAULT NOW(),
  INDEX idx_signal_name (signal_name),
  INDEX idx_issue_id (issue_id),
  INDEX idx_window (window_start, window_end)
);

-- Checkpoints table (for sync state)
CREATE TABLE sync_checkpoints (
  project VARCHAR(20) PRIMARY KEY,
  last_updated_at TIMESTAMP NOT NULL,
  last_sync_at TIMESTAMP DEFAULT NOW()
);
```

### Signals Engine

**Signal Computation Interface**
```python
from abc import ABC, abstractmethod
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class Signal(BaseModel):
    issue_id: Optional[str] = None  # None for aggregate signals
    signal_name: str
    value: float
    metadata: Optional[dict] = None
    window_start: Optional[datetime] = None
    window_end: Optional[datetime] = None

class SignalComputer(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        pass
    
    @abstractmethod
    def compute(self, issues: List[NormalizedIssue]) -> List[Signal]:
        pass
```

**Implemented Signals**
- `CycleTimeComputer` - Computes time from "In Progress" to resolution
- `LeadTimeComputer` - Computes time from creation to resolution
- `BlockedTimeComputer` - Sums duration in "Blocked" status
- `StalledTicketsComputer` - Identifies issues with no updates for N days
- `ReopenRateComputer` - Calculates percentage of reopened issues
- `AssigneeThroughputComputer` - Counts resolved issues per assignee
- `UntriagedBacklogComputer` - Counts issues missing priority/labels/estimates

**Signal Computation Queries**

Cycle Time:
```sql
WITH status_changes AS (
  SELECT 
    issue_id,
    MIN(CASE WHEN field = 'status' AND to_val = 'In Progress' THEN at END) AS started_at,
    MIN(CASE WHEN field = 'status' AND to_val IN ('Done', 'Resolved', 'Closed') THEN at END) AS done_at
  FROM changelogs
  WHERE field = 'status'
  GROUP BY issue_id
)
SELECT 
  issue_id,
  EXTRACT(EPOCH FROM (done_at - started_at)) / 3600 AS cycle_hours
FROM status_changes
WHERE started_at IS NOT NULL AND done_at IS NOT NULL;
```

Blocked Time:
```sql
WITH status_periods AS (
  SELECT 
    issue_id,
    at AS start_time,
    LEAD(at) OVER (PARTITION BY issue_id ORDER BY at) AS end_time,
    to_val AS status
  FROM changelogs
  WHERE field = 'status'
)
SELECT 
  issue_id,
  SUM(EXTRACT(EPOCH FROM (COALESCE(end_time, NOW()) - start_time)) / 3600) AS blocked_hours
FROM status_periods
WHERE status = 'Blocked'
GROUP BY issue_id;
```

Stalled Tickets:
```sql
SELECT 
  i.issue_id,
  i.summary,
  i.status,
  i.assignee_name,
  MAX(c.at) AS last_update,
  EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled
FROM issues i
LEFT JOIN changelogs c ON i.issue_id = c.issue_id
WHERE i.resolution IS NULL
GROUP BY i.issue_id, i.summary, i.status, i.assignee_name
HAVING MAX(c.at) < NOW() - INTERVAL '7 days'
ORDER BY days_stalled DESC;
```

Reopen Rate:
```sql
WITH reopened AS (
  SELECT DISTINCT issue_id
  FROM changelogs
  WHERE field = 'status'
    AND from_val IN ('Done', 'Resolved', 'Closed')
    AND to_val NOT IN ('Done', 'Resolved', 'Closed')
    AND at >= :window_start
    AND at <= :window_end
),
resolved AS (
  SELECT DISTINCT issue_id
  FROM changelogs
  WHERE field = 'status'
    AND to_val IN ('Done', 'Resolved', 'Closed')
    AND at >= :window_start
    AND at <= :window_end
)
SELECT 
  COUNT(DISTINCT r.issue_id) AS reopened_count,
  COUNT(DISTINCT res.issue_id) AS resolved_count,
  (COUNT(DISTINCT r.issue_id)::FLOAT / NULLIF(COUNT(DISTINCT res.issue_id), 0)) * 100 AS reopen_rate_pct
FROM resolved res
LEFT JOIN reopened r ON res.issue_id = r.issue_id;
```

Assignee Throughput:
```sql
SELECT 
  i.assignee_id,
  i.assignee_name,
  COUNT(*) AS resolved_count
FROM issues i
JOIN changelogs c ON i.issue_id = c.issue_id
WHERE c.field = 'status'
  AND c.to_val IN ('Done', 'Resolved', 'Closed')
  AND c.at >= :window_start
  AND c.at <= :window_end
GROUP BY i.assignee_id, i.assignee_name
ORDER BY resolved_count DESC;
```

Untriaged Backlog:
```sql
SELECT 
  COUNT(*) AS untriaged_count
FROM issues
WHERE status = 'To Do'
  AND (priority IS NULL OR priority = '' OR ARRAY_LENGTH(labels, 1) IS NULL);
```

### Search Index Schema (OpenSearch)

**Index Mapping**
```json
{
  "mappings": {
    "properties": {
      "issue_id": { "type": "keyword" },
      "project": { "type": "keyword" },
      "type": { "type": "keyword" },
      "summary": { "type": "text" },
      "description": { "type": "text" },
      "status": { "type": "keyword" },
      "created_at": { "type": "date" },
      "updated_at": { "type": "date" },
      "reporter": {
        "properties": {
          "id": { "type": "keyword" },
          "displayName": { "type": "text" }
        }
      },
      "assignee": {
        "properties": {
          "id": { "type": "keyword" },
          "displayName": { "type": "text" }
        }
      },
      "labels": { "type": "keyword" },
      "components": { "type": "keyword" },
      "priority": { "type": "keyword" },
      "resolution": { "type": "keyword" },
      "sprint_ids": { "type": "integer" }
    }
  }
}
```

## Data Models

The system uses a layered data model approach:

1. **Raw Layer**: Original JIRA JSON responses stored in `raw_json` JSONB column for audit and reprocessing
2. **Normalized Layer**: Structured relational tables (issues, changelogs, comments, sprints) for efficient querying
3. **Signal Layer**: Computed metrics stored in signals table with time windows and metadata
4. **Search Layer**: Denormalized documents in OpenSearch optimized for full-text and filtered queries

**Data Flow**
1. JIRA API returns raw JSON → stored in `issues.raw_json`
2. Normalization extracts fields → populates `issues`, `changelogs`, `comments` tables
3. Signals Engine queries normalized tables → computes metrics → stores in `signals` table
4. Dashboard queries both `signals` table and OpenSearch index for visualization

**Key Design Decisions**
- Store raw JSON for reprocessing without re-fetching from JIRA
- Use PostgreSQL arrays for labels/components to avoid join tables in PoC
- Denormalize user info (id + displayName) in multiple tables for query performance
- Use JSONB for flexible metadata in signals table
- Unique constraint on changelogs prevents duplicate changelog entries
- Separate sprint_history table for many-to-many relationship between issues and sprints


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Data Ingestion Properties

**Property 1: Issue data completeness**
*For any* JIRA issue fetched by the connector, the response SHALL contain all core fields (issue_id, project, type, summary, description, status, created_at, updated_at, resolution, priority, labels, components), user fields (reporter, assignee), and when applicable, changelog, comments, sprint history, and issue links.
**Validates: Requirements 1.2, 1.3, 1.4, 1.5, 1.6**

**Property 2: Idempotent data ingestion**
*For any* issue or changelog entry, processing the same data multiple times (via backfill, webhook, or delta poll) SHALL result in exactly one record in the Analytics Store, with the most recent data preserved.
**Validates: Requirements 2.5, 3.4, 4.3**

**Property 3: Watermark monotonicity**
*For any* page of results processed during backfill or delta poll, the checkpoint timestamp SHALL be updated to a value greater than or equal to the previous checkpoint, ensuring forward progress.
**Validates: Requirements 2.3, 4.2**

**Property 4: Webhook signature validation**
*For any* webhook event received, events with invalid signatures SHALL be rejected, and events with valid signatures SHALL be processed.
**Validates: Requirements 3.2, 16.4**

**Property 5: Dual storage consistency**
*For any* issue stored during ingestion, both the raw JSON and normalized relational records SHALL be persisted, and the normalized data SHALL be derivable from the raw JSON.
**Validates: Requirements 2.4**

**Property 6: TLS enforcement**
*For any* API request made to JIRA, the connection SHALL use TLS encryption.
**Validates: Requirements 16.3**

**Property 7: Error logging completeness**
*For any* API error or webhook event, the system SHALL create log entries containing response codes, request context, and delivery status.
**Validates: Requirements 3.5, 5.4, 16.5**

### Normalization Properties

**Property 8: Normalization field completeness**
*For any* raw JIRA issue, the normalized output SHALL contain all required fields: issue_id, project, type, summary, description, status, timestamps, users, labels, components, priority, and the normalized changelog, comments, sprint history, and links SHALL each contain their respective required fields (field/from/to/timestamp/user for changelog, id/author/created/body for comments, sprint_id/entered_at/left_at for sprints, type/issue_key for links).
**Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**

### Signal Computation Properties

**Property 9: Cycle time calculation correctness**
*For any* issue with status transitions, the cycle time SHALL be calculated as the duration in hours between the first transition to "In Progress" and the first transition to a resolved status (Done/Resolved/Closed), and for unresolved issues, cycle time SHALL be null or indicate incompleteness.
**Validates: Requirements 7.1, 7.2, 7.3, 7.4**

**Property 10: Blocked time calculation correctness**
*For any* issue with status transitions, the blocked time SHALL be the sum of all durations (in hours) spent in "Blocked" status, where each blocked period is calculated from entry to exit, and currently blocked issues SHALL include time up to the current timestamp.
**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5**

**Property 11: Stalled ticket identification**
*For any* unresolved issue, if the most recent changelog timestamp is more than N days in the past, the issue SHALL be identified as stalled with the issue_id and days since last update included in the output.
**Validates: Requirements 9.1, 9.2, 9.3, 9.4**

**Property 12: Reopen rate calculation correctness**
*For any* time window, the reopen rate SHALL be calculated as (count of issues that transitioned from resolved to unresolved / count of issues that transitioned to resolved) * 100, considering only changelogs within the window.
**Validates: Requirements 10.1, 10.2, 10.3, 10.4**

**Property 13: Assignee throughput calculation correctness**
*For any* assignee and time window, the throughput SHALL be the count of issues resolved by that assignee within the window, grouped by assignee ID and display name, with the signal record containing assignee identifier, count, and time window.
**Validates: Requirements 11.1, 11.2, 11.4**

**Property 14: Untriaged backlog identification**
*For any* issue in "To Do" status, if it is missing priority, labels, or estimates, it SHALL be counted as untriaged, and the output SHALL include the issue_id and which fields are missing.
**Validates: Requirements 12.1, 12.2, 12.3, 12.4**

### Storage Properties

**Property 15: Analytics store data completeness**
*For any* normalized data (issue, changelog, comment, sprint, or signal), all required fields SHALL be present in the corresponding database table record (issues table: issue_id, project, type, summary, status, timestamps, assignee, reporter, priority, resolution, labels, raw_json; changelogs table: id, issue_id, timestamp, field, from_val, to_val, user; comments table: id, issue_id, author, created_at, body; sprints table: sprint_id, name, start_date, end_date; signals table: issue_id, signal_name, value, window_start, window_end).
**Validates: Requirements 13.1, 13.2, 13.3, 13.4, 13.5**

**Property 16: Signal persistence**
*For any* computed signal (cycle time, blocked time, stalled ticket, reopen rate, throughput, untriaged count), the signal SHALL be stored in the signals table with issue_id (or null for aggregates), signal_name, and value.
**Validates: Requirements 7.5**

### Search Index Properties

**Property 17: Search index data completeness**
*For any* issue indexed in OpenSearch, the document SHALL contain issue_id, project, type, summary, description, status, assignee, reporter, labels, and components.
**Validates: Requirements 14.1**

**Property 18: Search index upsert idempotency**
*For any* issue, indexing the same issue multiple times SHALL result in exactly one document in the search index with the most recent data.
**Validates: Requirements 14.2**

**Property 19: Search capabilities**
*For any* indexed issue, full-text search SHALL work on summary and description fields, and filtering SHALL work on project, status, assignee, sprint, and labels fields.
**Validates: Requirements 14.3, 14.4**

### Dashboard Properties

**Property 20: Dashboard filter scoping**
*For any* sprint or assignee filter applied on the dashboard, all displayed metrics SHALL reflect only issues within the selected sprint or assigned to the selected user.
**Validates: Requirements 15.4, 15.5**

## Error Handling

The system implements comprehensive error handling across all components:

**JIRA Connector Error Handling**
- **Rate Limiting (429)**: Exponential backoff with jitter (initial delay: 1s, max delay: 60s, multiplier: 2)
- **Server Errors (5xx)**: Retry up to 3 times with exponential backoff
- **Client Errors (4xx)**: Log error and skip (no retry for bad requests)
- **Network Errors**: Retry with backoff, circuit breaker after 5 consecutive failures
- **Timeout Handling**: 30s timeout for API requests, retry on timeout
- **Webhook Validation Failures**: Return 401 and log security event

**Normalization Error Handling**
- **Missing Required Fields**: Log warning, use default values where possible, skip record if critical fields missing
- **Type Conversion Errors**: Log error with field name and value, use null for failed conversions
- **Invalid Timestamps**: Log error, use current timestamp or null depending on field criticality

**Signals Engine Error Handling**
- **Missing Changelog Data**: Skip signal computation for that issue, log warning
- **Division by Zero**: Return 0 or null for rate calculations with zero denominator
- **Invalid Time Windows**: Log error and skip computation
- **Database Query Failures**: Retry query up to 2 times, log error if persistent

**Storage Error Handling**
- **Unique Constraint Violations**: Treat as duplicate, update existing record
- **Foreign Key Violations**: Log error, attempt to insert parent record first, skip if parent cannot be created
- **Connection Failures**: Retry with exponential backoff, use connection pooling with health checks
- **Transaction Failures**: Rollback and retry entire transaction up to 2 times

**Search Index Error Handling**
- **Indexing Failures**: Log error, queue for retry (up to 3 attempts)
- **Bulk Operation Failures**: Process successful items, retry failed items individually
- **Connection Failures**: Circuit breaker pattern, fallback to database queries

**Dashboard Error Handling**
- **Query Timeouts**: Return cached data if available, show error message to user
- **Missing Data**: Display "N/A" or 0 with indicator that data is unavailable
- **Invalid Filters**: Reset to default filter values, log validation error

## Testing Strategy

The JIRA Analytics PoC will employ a dual testing approach combining unit tests and property-based tests to ensure comprehensive coverage and correctness.

### Unit Testing

Unit tests will verify specific examples, integration points, and edge cases:

**JIRA Connector Tests**
- Authentication with valid OAuth tokens succeeds
- Authentication with invalid tokens fails appropriately
- Webhook registration includes all required event types
- Webhook events without changelog trigger API enrichment call
- Rate limit headers are respected
- 429 responses trigger exponential backoff
- 5xx errors trigger retry logic
- Batch writes group multiple records efficiently

**Normalization Tests**
- Sample JIRA issue JSON normalizes to expected schema
- Missing optional fields handled gracefully with defaults
- Invalid timestamp formats handled with error logging
- Empty changelog arrays processed without errors

**Signals Engine Tests**
- Issue with single "In Progress" → "Done" transition computes correct cycle time
- Issue with multiple blocked periods sums blocked time correctly
- Empty changelog returns null cycle time
- Zero resolved issues returns 0% reopen rate

**Storage Tests**
- Duplicate issue upsert updates existing record
- Foreign key constraints enforced correctly
- JSONB raw_json field stores and retrieves complex objects
- Unique constraint on changelogs prevents duplicates

**Search Index Tests**
- Issue document indexed with all required fields
- Full-text search on summary returns relevant results
- Filter by status returns only matching issues

**Dashboard Tests**
- Sprint filter scopes metrics to selected sprint
- Assignee filter scopes metrics to selected assignee
- Top-row metrics query returns expected structure

### Property-Based Testing

Property-based tests will verify universal properties across all inputs using **Hypothesis** (for Python components). Each property-based test will run a minimum of 100 iterations.

**Configuration**
```python
from hypothesis import given, settings

# Configure all property tests to run 100+ iterations
@settings(max_examples=100)
```

**Test Tagging Convention**
Each property-based test will include a comment tag referencing the design document property:
```python
# **Feature: jira-analytics-poc, Property 1: Issue data completeness**
```

**Property Test Implementations**

**Property 1: Issue data completeness**
```python
# **Feature: jira-analytics-poc, Property 1: Issue data completeness**
@given(generate_jira_issue())
@settings(max_examples=100)
def test_issue_data_completeness(jira_issue):
    fetched = connector.fetch_issue(jira_issue['key'])
    assert 'issue_id' in fetched
    assert 'project' in fetched
    assert 'type' in fetched
    assert 'summary' in fetched
    assert 'description' in fetched
    assert 'status' in fetched
    assert 'created_at' in fetched
    assert 'updated_at' in fetched
    assert 'reporter' in fetched
    assert 'assignee' in fetched
    if jira_issue.get('has_changelog'):
        assert fetched['changelog'] is not None
```

**Property 2: Idempotent data ingestion**
```python
# **Feature: jira-analytics-poc, Property 2: Idempotent data ingestion**
@given(generate_normalized_issue())
@settings(max_examples=100)
def test_idempotent_data_ingestion(issue):
    store.upsert_issue(issue)
    store.upsert_issue(issue)  # Insert twice
    count = store.count_issues(issue_id=issue.issue_id)
    assert count == 1
```

**Property 3: Watermark monotonicity**
```python
# **Feature: jira-analytics-poc, Property 3: Watermark monotonicity**
@given(st.lists(generate_issue_with_timestamp(), min_size=1))
@settings(max_examples=100)
def test_watermark_monotonicity(issues):
    initial_checkpoint = connector.get_checkpoint('TEST')
    connector.process_page(issues)
    new_checkpoint = connector.get_checkpoint('TEST')
    assert new_checkpoint >= initial_checkpoint
```

**Property 9: Cycle time calculation correctness**
```python
# **Feature: jira-analytics-poc, Property 9: Cycle time calculation correctness**
@given(generate_issue_with_status_transitions())
@settings(max_examples=100)
def test_cycle_time_calculation(issue):
    cycle_time = signals_engine.compute_cycle_time(issue)
    
    in_progress_time = next(
        (c.at for c in issue.changelog if c.field == 'status' and c.to_val == 'In Progress'),
        None
    )
    done_time = next(
        (c.at for c in issue.changelog if c.field == 'status' and c.to_val in ['Done', 'Resolved', 'Closed']),
        None
    )
    
    if in_progress_time and done_time:
        expected_hours = (done_time - in_progress_time).total_seconds() / 3600
        assert abs(cycle_time - expected_hours) < 0.01
    else:
        assert cycle_time is None
```

**Property 10: Blocked time calculation correctness**
```python
# **Feature: jira-analytics-poc, Property 10: Blocked time calculation correctness**
@given(generate_issue_with_blocked_periods())
@settings(max_examples=100)
def test_blocked_time_calculation(issue):
    blocked_time = signals_engine.compute_blocked_time(issue)
    
    # Calculate expected blocked time from changelog
    expected_hours = 0
    blocked_start = None
    sorted_changelog = sorted(issue.changelog, key=lambda c: c.at)
    
    for change in sorted_changelog:
        if change.field == 'status' and change.to_val == 'Blocked':
            blocked_start = change.at
        elif change.field == 'status' and change.from_val == 'Blocked' and blocked_start:
            expected_hours += (change.at - blocked_start).total_seconds() / 3600
            blocked_start = None
    
    assert abs(blocked_time - expected_hours) < 0.01
```

**Property 8: Normalization field completeness**
```python
# **Feature: jira-analytics-poc, Property 8: Normalization field completeness**
@given(generate_raw_jira_issue())
@settings(max_examples=100)
def test_normalization_field_completeness(raw_issue):
    normalized = normalizer.normalize_issue(raw_issue)
    
    # Check required fields
    assert normalized.issue_id is not None
    assert normalized.project is not None
    assert normalized.type is not None
    assert normalized.summary is not None
    assert normalized.status is not None
    assert normalized.created_at is not None
    assert normalized.updated_at is not None
    
    # Check changelog entries have required fields
    for entry in normalized.changelog:
        assert entry.at is not None
        assert entry.field is not None
        assert entry.by is not None
    
    # Check comments have required fields
    for comment in normalized.comments:
        assert comment.id is not None
        assert comment.author is not None
        assert comment.created is not None
        assert comment.body is not None
```

**Property 15: Analytics store data completeness**
```python
# **Feature: jira-analytics-poc, Property 15: Analytics store data completeness**
@given(generate_normalized_issue())
@settings(max_examples=100)
def test_analytics_store_data_completeness(issue):
    store.upsert_issue(issue)
    stored = store.get_issue(issue.issue_id)
    
    assert stored.issue_id == issue.issue_id
    assert stored.project == issue.project
    assert stored.type == issue.type
    assert stored.summary == issue.summary
    assert stored.status == issue.status
    assert stored.raw_json is not None
```

**Property 18: Search index upsert idempotency**
```python
# **Feature: jira-analytics-poc, Property 18: Search index upsert idempotency**
@given(generate_normalized_issue())
@settings(max_examples=100)
def test_search_index_upsert_idempotency(issue):
    search_index.index_issue(issue)
    search_index.index_issue(issue)  # Index twice
    search_index.refresh()
    
    results = search_index.search(term={'issue_id': issue.issue_id})
    assert results['hits']['total']['value'] == 1
```

**Property 20: Dashboard filter scoping**
```python
# **Feature: jira-analytics-poc, Property 20: Dashboard filter scoping**
@given(st.lists(generate_normalized_issue(), min_size=5), st.text())
@settings(max_examples=100)
def test_dashboard_filter_scoping(issues, selected_assignee):
    # Store all issues
    for issue in issues:
        store.upsert_issue(issue)
    
    # Query with assignee filter
    metrics = dashboard.get_metrics(assignee=selected_assignee)
    
    # Verify all issues in metrics belong to selected assignee
    issues_in_metrics = store.get_issues(assignee_id=selected_assignee)
    assert metrics['total_issues'] == len(issues_in_metrics)
```

### Test Data Generators

Smart generators will be implemented to create valid test data:

```typescript
// Generate valid JIRA issue with realistic structure
function generateJiraIssue() {
  return fc.record({
    key: fc.string({ minLength: 3, maxLength: 20 }).map(s => `PROJ-${s}`),
    fields: fc.record({
      summary: fc.lorem({ maxCount: 10 }),
      description: fc.lorem({ maxCount: 50 }),
      status: fc.constantFrom('To Do', 'In Progress', 'Blocked', 'Done'),
      issuetype: fc.record({ name: fc.constantFrom('Story', 'Bug', 'Task') }),
      priority: fc.constantFrom('Low', 'Medium', 'High', 'Critical'),
      created: fc.date().map(d => d.toISOString()),
      updated: fc.date().map(d => d.toISOString()),
      reporter: generateUser(),
      assignee: fc.option(generateUser()),
    }),
    hasChangelog: fc.boolean(),
  });
}

// Generate issue with status transitions for cycle time testing
function generateIssueWithStatusTransitions() {
  return fc.record({
    issue_id: fc.string(),
    changelog: fc.array(
      fc.record({
        at: fc.date().map(d => d.toISOString()),
        field: fc.constant('status'),
        from: fc.constantFrom('To Do', 'In Progress', 'Blocked'),
        to: fc.constantFrom('In Progress', 'Blocked', 'Done', 'Resolved'),
        by: fc.string(),
      }),
      { minLength: 1, maxLength: 10 }
    ).map(changes => changes.sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime())),
  });
}

// Generate issue with blocked periods
function generateIssueWithBlockedPeriods() {
  return fc.record({
    issue_id: fc.string(),
    changelog: fc.array(
      fc.record({
        at: fc.date().map(d => d.toISOString()),
        field: fc.constant('status'),
        from: fc.string(),
        to: fc.string(),
        by: fc.string(),
      }),
      { minLength: 2, maxLength: 20 }
    ).chain(changes => {
      // Ensure at least one blocked period
      const sorted = changes.sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime());
      sorted[0].to = 'Blocked';
      sorted[1].from = 'Blocked';
      sorted[1].to = 'In Progress';
      return fc.constant(sorted);
    }),
  });
}
```

### Integration Testing

Integration tests will verify end-to-end flows:
- Backfill → Normalization → Storage → Signal Computation → Dashboard Query
- Webhook → Enrichment → Normalization → Storage → Search Index
- Delta Poll → Deduplication → Storage

### Test Data Generators

Smart generators will be implemented to create valid test data:

```python
from hypothesis import strategies as st
from datetime import datetime, timedelta
import random

# Generate valid JIRA issue with realistic structure
@st.composite
def generate_jira_issue(draw):
    return {
        'key': f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}",
        'fields': {
            'summary': draw(st.text(min_size=5, max_size=100)),
            'description': draw(st.text(min_size=10, max_size=500)),
            'status': {'name': draw(st.sampled_from(['To Do', 'In Progress', 'Blocked', 'Done']))},
            'issuetype': {'name': draw(st.sampled_from(['Story', 'Bug', 'Task']))},
            'priority': {'name': draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical']))},
            'created': draw(st.datetimes(min_value=datetime(2020, 1, 1))).isoformat(),
            'updated': draw(st.datetimes(min_value=datetime(2020, 1, 1))).isoformat(),
            'reporter': draw(generate_user()),
            'assignee': draw(st.one_of(st.none(), generate_user())),
        },
        'has_changelog': draw(st.booleans()),
    }

@st.composite
def generate_user(draw):
    return {
        'accountId': draw(st.text(min_size=10, max_size=20)),
        'displayName': draw(st.text(min_size=3, max_size=50)),
        'emailAddress': draw(st.emails()),
    }

# Generate issue with status transitions for cycle time testing
@st.composite
def generate_issue_with_status_transitions(draw):
    num_changes = draw(st.integers(min_value=1, max_value=10))
    base_time = datetime(2024, 1, 1)
    
    changelog = []
    for i in range(num_changes):
        changelog.append(ChangelogEntry(
            at=base_time + timedelta(hours=i),
            field='status',
            from_val=draw(st.sampled_from(['To Do', 'In Progress', 'Blocked'])),
            to_val=draw(st.sampled_from(['In Progress', 'Blocked', 'Done', 'Resolved'])),
            by=draw(st.text(min_size=5, max_size=20))
        ))
    
    return NormalizedIssue(
        issue_id=draw(st.text(min_size=5, max_size=20)),
        project='TEST',
        type='Story',
        summary='Test issue',
        description='Test description',
        status='Done',
        created_at=base_time,
        updated_at=base_time + timedelta(hours=num_changes),
        reporter=User(id='user1', display_name='User 1'),
        assignee=User(id='user2', display_name='User 2'),
        labels=[],
        components=[],
        priority='Medium',
        resolution='Done',
        changelog=sorted(changelog, key=lambda c: c.at),
        comments=[],
        sprint_history=[],
        fix_versions=[],
        issue_links=[],
        raw_json={}
    )

# Generate issue with blocked periods
@st.composite
def generate_issue_with_blocked_periods(draw):
    num_changes = draw(st.integers(min_value=2, max_value=20))
    base_time = datetime(2024, 1, 1)
    
    changelog = []
    for i in range(num_changes):
        changelog.append(ChangelogEntry(
            at=base_time + timedelta(hours=i),
            field='status',
            from_val=draw(st.text(min_size=3, max_size=20)),
            to_val=draw(st.text(min_size=3, max_size=20)),
            by=draw(st.text(min_size=5, max_size=20))
        ))
    
    # Ensure at least one blocked period
    changelog[0].to_val = 'Blocked'
    changelog[1].from_val = 'Blocked'
    changelog[1].to_val = 'In Progress'
    
    return NormalizedIssue(
        issue_id=draw(st.text(min_size=5, max_size=20)),
        project='TEST',
        type='Story',
        summary='Test issue',
        description='Test description',
        status='In Progress',
        created_at=base_time,
        updated_at=base_time + timedelta(hours=num_changes),
        reporter=User(id='user1', display_name='User 1'),
        assignee=User(id='user2', display_name='User 2'),
        labels=[],
        components=[],
        priority='Medium',
        resolution=None,
        changelog=sorted(changelog, key=lambda c: c.at),
        comments=[],
        sprint_history=[],
        fix_versions=[],
        issue_links=[],
        raw_json={}
    )

@st.composite
def generate_normalized_issue(draw):
    base_time = draw(st.datetimes(min_value=datetime(2020, 1, 1)))
    return NormalizedIssue(
        issue_id=f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}",
        project=draw(st.text(min_size=2, max_size=10)),
        type=draw(st.sampled_from(['Story', 'Bug', 'Task'])),
        summary=draw(st.text(min_size=5, max_size=100)),
        description=draw(st.text(min_size=10, max_size=500)),
        status=draw(st.sampled_from(['To Do', 'In Progress', 'Blocked', 'Done'])),
        created_at=base_time,
        updated_at=base_time + timedelta(days=draw(st.integers(min_value=0, max_value=30))),
        reporter=User(id=draw(st.text(min_size=5, max_size=20)), display_name=draw(st.text(min_size=3, max_size=50))),
        assignee=draw(st.one_of(st.none(), st.builds(User, id=st.text(min_size=5, max_size=20), display_name=st.text(min_size=3, max_size=50)))),
        labels=draw(st.lists(st.text(min_size=2, max_size=20), max_size=5)),
        components=draw(st.lists(st.text(min_size=2, max_size=20), max_size=3)),
        priority=draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical'])),
        resolution=draw(st.one_of(st.none(), st.sampled_from(['Done', 'Resolved', 'Closed']))),
        changelog=[],
        comments=[],
        sprint_history=[],
        fix_versions=[],
        issue_links=[],
        raw_json={}
    )

@st.composite
def generate_raw_jira_issue(draw):
    return {
        'key': f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}",
        'fields': {
            'project': {'key': draw(st.text(min_size=2, max_size=10))},
            'issuetype': {'name': draw(st.sampled_from(['Story', 'Bug', 'Task']))},
            'summary': draw(st.text(min_size=5, max_size=100)),
            'description': draw(st.text(min_size=10, max_size=500)),
            'status': {'name': draw(st.sampled_from(['To Do', 'In Progress', 'Blocked', 'Done']))},
            'created': draw(st.datetimes(min_value=datetime(2020, 1, 1))).isoformat(),
            'updated': draw(st.datetimes(min_value=datetime(2020, 1, 1))).isoformat(),
            'reporter': draw(generate_user()),
            'assignee': draw(st.one_of(st.none(), generate_user())),
            'labels': draw(st.lists(st.text(min_size=2, max_size=20), max_size=5)),
            'components': draw(st.lists(st.builds(dict, name=st.text(min_size=2, max_size=20)), max_size=3)),
            'priority': {'name': draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical']))},
            'resolution': draw(st.one_of(st.none(), st.builds(dict, name=st.sampled_from(['Done', 'Resolved', 'Closed'])))),
        },
        'changelog': {
            'histories': draw(st.lists(st.builds(dict, 
                created=st.datetimes(min_value=datetime(2020, 1, 1)).map(lambda d: d.isoformat()),
                items=st.lists(st.builds(dict,
                    field=st.sampled_from(['status', 'assignee', 'labels']),
                    fromString=st.one_of(st.none(), st.text(min_size=2, max_size=50)),
                    toString=st.one_of(st.none(), st.text(min_size=2, max_size=50))
                ), min_size=1, max_size=3),
                author=generate_user()
            ), max_size=10))
        },
        'comment': {
            'comments': draw(st.lists(st.builds(dict,
                id=st.text(min_size=5, max_size=20),
                author=generate_user(),
                created=st.datetimes(min_value=datetime(2020, 1, 1)).map(lambda d: d.isoformat()),
                body=st.text(min_size=10, max_size=500)
            ), max_size=10))
        }
    }

@st.composite
def generate_issue_with_timestamp(draw):
    return {
        'issue_id': f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}",
        'updated_at': draw(st.datetimes(min_value=datetime(2020, 1, 1)))
    }
```

### Test Execution

- Unit tests run on every commit via CI/CD
- Property-based tests run on every commit (100 iterations each)
- Integration tests run on pull requests
- Performance tests run nightly against staging environment

