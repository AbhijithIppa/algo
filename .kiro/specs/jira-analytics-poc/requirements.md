# Requirements Document

## Introduction

The JIRA Analytics PoC is a proof-of-concept system that ingests data from JIRA projects, computes actionable engineering signals (cycle time, blocked time, reopen rate, throughput, etc.), and surfaces these insights through a lightweight analytics store and dashboard. The system supports both initial backfill and near-real-time updates via webhooks and incremental polling to provide teams with visibility into their development workflow health.

## Glossary

- **JIRA Connector**: The service component responsible for authenticating with JIRA, fetching issue data, and handling webhook events
- **Normalized Schema**: A consistent JSON structure representing JIRA issues, changelogs, comments, and sprint history
- **Analytics Store**: A PostgreSQL database storing normalized JIRA data and computed signals
- **Signals Engine**: The component that computes higher-order metrics from raw JIRA data
- **Cycle Time**: Duration from when an issue enters "In Progress" status to resolution
- **Lead Time**: Duration from issue creation to resolution
- **Blocked Time**: Total duration an issue spends in "Blocked" status
- **Stalled Ticket**: An issue with no changelog updates for more than N days while unresolved
- **Reopen Rate**: Percentage of resolved issues that are subsequently reopened
- **Backfill**: Initial bulk import of historical JIRA data
- **Delta Poll**: Incremental sync that queries JIRA for issues updated since last checkpoint
- **Webhook**: Real-time event notification from JIRA when issues are created or updated
- **Search Index**: OpenSearch index enabling fast full-text and filtered queries

## Requirements

### Requirement 1

**User Story:** As a JIRA connector service, I want to authenticate with JIRA and fetch issue data, so that I can ingest project information into the analytics system.

#### Acceptance Criteria

1. WHEN the JIRA Connector initializes THEN the system SHALL authenticate using OAuth 2.0 or API tokens stored securely
2. WHEN the JIRA Connector requests issue data THEN the system SHALL include core fields (issue key, type, summary, description, status, created, updated, resolution, priority, labels, components)
3. WHEN the JIRA Connector requests issue data THEN the system SHALL include user fields (reporter, assignee, watchers)
4. WHEN the JIRA Connector requests issue data THEN the system SHALL expand changelog to retrieve full status, assignee, resolution, and label history
5. WHEN the JIRA Connector requests issue data THEN the system SHALL include comments with body, author, and created timestamp
6. WHEN the JIRA Connector requests issue data THEN the system SHALL include sprint history and issue links

### Requirement 2

**User Story:** As a JIRA connector service, I want to perform initial backfill of historical data, so that the analytics system has complete project history.

#### Acceptance Criteria

1. WHEN the JIRA Connector performs backfill THEN the system SHALL paginate through the JIRA search API using JQL queries
2. WHEN the JIRA Connector fetches issues during backfill THEN the system SHALL expand changelog to retrieve complete history
3. WHEN the JIRA Connector completes a page of results THEN the system SHALL persist a high-watermark timestamp based on updated_at
4. WHEN the JIRA Connector stores backfilled data THEN the system SHALL write both raw JSON and normalized records to the Analytics Store
5. WHEN the JIRA Connector encounters duplicate records THEN the system SHALL deduplicate by issue key and changelog ID using atomic upserts

### Requirement 3

**User Story:** As a JIRA connector service, I want to handle webhook events from JIRA, so that the analytics system receives near-real-time updates.

#### Acceptance Criteria

1. WHEN the JIRA Connector registers webhooks THEN the system SHALL subscribe to jira:issue_created, jira:issue_updated, comment_created, comment_updated, and jira:version_released events
2. WHEN the JIRA Connector receives a webhook event THEN the system SHALL validate the event signature and payload
3. WHEN a webhook indicates an issue update without changelog THEN the system SHALL call the JIRA API with expand=changelog to retrieve missing data
4. WHEN the JIRA Connector processes a webhook event THEN the system SHALL upsert normalized data to the Analytics Store with idempotency guarantees
5. WHEN the JIRA Connector receives webhook events THEN the system SHALL log delivery status and API response codes

### Requirement 4

**User Story:** As a JIRA connector service, I want to perform incremental delta polling, so that the system captures any missed webhook events.

#### Acceptance Criteria

1. WHEN the JIRA Connector runs delta poll THEN the system SHALL query JIRA using JQL with updated >= last_checkpoint
2. WHEN the JIRA Connector completes delta poll THEN the system SHALL update the checkpoint timestamp to the latest processed update time
3. WHEN the JIRA Connector finds issues during delta poll THEN the system SHALL deduplicate against existing records before upserting
4. WHEN the JIRA Connector runs delta poll THEN the system SHALL execute on a configurable periodic schedule

### Requirement 5

**User Story:** As a JIRA connector service, I want to handle API rate limits and errors gracefully, so that the system remains resilient during ingestion.

#### Acceptance Criteria

1. WHEN the JIRA Connector receives a 429 rate limit response THEN the system SHALL apply exponential backoff with jitter before retrying
2. WHEN the JIRA Connector receives a 5xx server error THEN the system SHALL retry with exponential backoff up to a maximum retry count
3. WHEN the JIRA Connector detects rate limit headers THEN the system SHALL respect the rate limits indicated by Atlassian
4. WHEN the JIRA Connector encounters persistent errors THEN the system SHALL log error details including response codes and request context
5. WHEN the JIRA Connector writes to the Analytics Store THEN the system SHALL batch writes to reduce transaction overhead

### Requirement 6

**User Story:** As a normalization layer, I want to transform raw JIRA data into a consistent schema, so that downstream components work with standardized data structures.

#### Acceptance Criteria

1. WHEN the Normalized Schema receives raw JIRA issue data THEN the system SHALL map fields to a consistent JSON structure with issue_id, project, type, summary, description, status, timestamps, users, labels, components, and priority
2. WHEN the Normalized Schema processes changelog entries THEN the system SHALL extract field, from_val, to_val, timestamp, and user for each change
3. WHEN the Normalized Schema processes comments THEN the system SHALL extract comment ID, author, created timestamp, and body
4. WHEN the Normalized Schema processes sprint history THEN the system SHALL extract sprint_id, entered_at, and left_at timestamps
5. WHEN the Normalized Schema processes issue links THEN the system SHALL extract link type and related issue keys

### Requirement 7

**User Story:** As a signals engine, I want to compute cycle time from issue changelogs, so that teams can measure time from start to completion.

#### Acceptance Criteria

1. WHEN the Signals Engine computes cycle time THEN the system SHALL identify the first transition to "In Progress" status as the start time
2. WHEN the Signals Engine computes cycle time THEN the system SHALL identify the first transition to a resolved status as the end time
3. WHEN the Signals Engine computes cycle time THEN the system SHALL calculate duration in hours between start and end timestamps
4. WHEN the Signals Engine computes cycle time for an unresolved issue THEN the system SHALL return null or indicate incomplete cycle
5. WHEN the Signals Engine stores cycle time THEN the system SHALL write the signal value to the Analytics Store with issue_id and signal_name

### Requirement 8

**User Story:** As a signals engine, I want to compute blocked time from status transitions, so that teams can identify issues experiencing delays.

#### Acceptance Criteria

1. WHEN the Signals Engine computes blocked time THEN the system SHALL identify all transitions into "Blocked" status
2. WHEN the Signals Engine computes blocked time THEN the system SHALL calculate duration between entering and leaving "Blocked" status
3. WHEN the Signals Engine computes blocked time THEN the system SHALL sum all blocked durations for issues with multiple blocked periods
4. WHEN the Signals Engine computes blocked time THEN the system SHALL express the result in hours
5. WHEN an issue remains in "Blocked" status THEN the system SHALL calculate blocked time up to the current timestamp

### Requirement 9

**User Story:** As a signals engine, I want to identify stalled tickets, so that teams can surface issues that have stopped progressing.

#### Acceptance Criteria

1. WHEN the Signals Engine identifies stalled tickets THEN the system SHALL check for issues with no changelog updates for more than N configurable days
2. WHEN the Signals Engine identifies stalled tickets THEN the system SHALL exclude resolved issues from the stalled list
3. WHEN the Signals Engine identifies stalled tickets THEN the system SHALL include the issue_id and days since last update in the signal output
4. WHEN the Signals Engine computes stalled tickets THEN the system SHALL use the most recent changelog timestamp for comparison

### Requirement 10

**User Story:** As a signals engine, I want to compute reopen rate, so that teams can measure issue quality and premature closures.

#### Acceptance Criteria

1. WHEN the Signals Engine computes reopen rate THEN the system SHALL count issues that transitioned from resolved to unresolved status
2. WHEN the Signals Engine computes reopen rate THEN the system SHALL count total resolved issues in the time window
3. WHEN the Signals Engine computes reopen rate THEN the system SHALL calculate the percentage as (reopened_count / resolved_count) * 100
4. WHEN the Signals Engine computes reopen rate over a time window THEN the system SHALL filter changelogs by the window_start and window_end timestamps

### Requirement 11

**User Story:** As a signals engine, I want to compute assignee throughput, so that teams can understand individual and team velocity.

#### Acceptance Criteria

1. WHEN the Signals Engine computes assignee throughput THEN the system SHALL count resolved issues per assignee within a time window
2. WHEN the Signals Engine computes assignee throughput THEN the system SHALL group results by assignee ID and display name
3. WHEN the Signals Engine computes assignee throughput THEN the system SHALL support grouping by sprint or calendar week
4. WHEN the Signals Engine stores assignee throughput THEN the system SHALL include assignee identifier, count, and time window in the signal record

### Requirement 12

**User Story:** As a signals engine, I want to identify untriaged backlog items, so that teams can prioritize grooming activities.

#### Acceptance Criteria

1. WHEN the Signals Engine identifies untriaged items THEN the system SHALL find issues in "To Do" status
2. WHEN the Signals Engine identifies untriaged items THEN the system SHALL check for missing priority, labels, or story point estimates
3. WHEN the Signals Engine identifies untriaged items THEN the system SHALL count the total untriaged issues
4. WHEN the Signals Engine identifies untriaged items THEN the system SHALL include issue_id and missing fields in the signal output

### Requirement 13

**User Story:** As an analytics store, I want to persist normalized JIRA data in relational tables, so that signals can be computed efficiently.

#### Acceptance Criteria

1. WHEN the Analytics Store receives normalized issue data THEN the system SHALL insert or update records in the issues table with issue_id, project, type, summary, status, timestamps, assignee, reporter, priority, resolution, labels, and raw_json
2. WHEN the Analytics Store receives changelog data THEN the system SHALL insert records in the changelogs table with id, issue_id, timestamp, field, from_val, to_val, and user
3. WHEN the Analytics Store receives comment data THEN the system SHALL insert records in the comments table with id, issue_id, author, created_at, and body
4. WHEN the Analytics Store receives sprint data THEN the system SHALL insert or update records in the sprints table with sprint_id, name, start_date, and end_date
5. WHEN the Analytics Store receives computed signals THEN the system SHALL insert records in the signals table with issue_id, signal_name, value, window_start, and window_end

### Requirement 14

**User Story:** As a search index, I want to index normalized JIRA data in OpenSearch, so that users can perform fast full-text and filtered queries.

#### Acceptance Criteria

1. WHEN the Search Index receives normalized issue data THEN the system SHALL index documents with issue_id, project, type, summary, description, status, assignee, reporter, labels, and components
2. WHEN the Search Index receives updated issue data THEN the system SHALL update the existing document or create a new one if it does not exist
3. WHEN the Search Index indexes issue data THEN the system SHALL enable full-text search on summary and description fields
4. WHEN the Search Index indexes issue data THEN the system SHALL enable filtering by project, status, assignee, sprint, and labels

### Requirement 15

**User Story:** As a dashboard user, I want to view key performance indicators, so that I can understand team workflow health at a glance.

#### Acceptance Criteria

1. WHEN the dashboard displays top-row metrics THEN the system SHALL show untriaged issue count, average cycle time for the last 30 days, blocked hours per week, and reopen rate percentage
2. WHEN the dashboard displays per-assignee metrics THEN the system SHALL show throughput (resolved issues in last 14 days) and stalled ticket count (no updates for 7+ days)
3. WHEN the dashboard displays risk metrics THEN the system SHALL show issues blocked by unresolved blockers and the top 10 longest-blocked issues
4. WHEN the dashboard user filters by sprint THEN the system SHALL update all metrics to reflect only issues in the selected sprint
5. WHEN the dashboard user filters by assignee THEN the system SHALL update all metrics to reflect only issues assigned to the selected user

### Requirement 16

**User Story:** As a system administrator, I want the connector to handle security and authentication properly, so that JIRA credentials are protected and access is controlled.

#### Acceptance Criteria

1. WHEN the JIRA Connector stores credentials THEN the system SHALL use a secrets manager or secure environment variables
2. WHEN the JIRA Connector authenticates THEN the system SHALL use a least-privilege JIRA account scoped to read the specified projects
3. WHEN the JIRA Connector communicates with JIRA THEN the system SHALL use TLS for all API requests
4. WHEN the JIRA Connector receives webhook events THEN the system SHALL validate event signatures to prevent unauthorized requests
5. WHEN the JIRA Connector logs operations THEN the system SHALL audit API errors and webhook receipt statuses
