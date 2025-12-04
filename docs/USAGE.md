# JIRA Analytics PoC - Usage Guide

This guide provides detailed instructions for using the JIRA Analytics PoC system.

## Table of Contents

1. [Getting Started](#getting-started)
2. [Running the Demo](#running-the-demo)
3. [Data Ingestion](#data-ingestion)
4. [Signal Computation](#signal-computation)
5. [Querying Data](#querying-data)
6. [Dashboard Usage](#dashboard-usage)
7. [API Reference](#api-reference)
8. [Common Workflows](#common-workflows)

## Getting Started

### Prerequisites

Before using the system, ensure you have:

1. ✅ Docker and Docker Compose installed
2. ✅ Python 3.9+ installed
3. ✅ JIRA account with API access
4. ✅ `.env` file configured (copy from `.env.example`)
5. ✅ Services running: `docker-compose up -d`
6. ✅ Database migrations applied: `python -m src.storage.migrations migrate`

### Verify Setup

Run the demo script to verify everything is working:

```bash
python demo.py --quick
```

This will check:
- Database connectivity
- Configuration validity
- Data presence
- Service health

## Running the Demo

The interactive demo script (`demo.py`) is the best way to explore the system.

### Full Demo

Runs all demos including backfill and signal computation:

```bash
python demo.py
```

### Quick Demo

Skips backfill and signals, just shows data verification and instructions:

```bash
python demo.py --quick
```

### Project-Specific Demo

Run demo for a specific JIRA project:

```bash
python demo.py --project YOUR_PROJECT_KEY
```

### Skip Specific Demos

```bash
# Skip backfill only
python demo.py --skip-backfill

# Skip signal computation only
python demo.py --skip-signals
```

## Data Ingestion

The system supports three methods of data ingestion:

### 1. Initial Backfill

Backfill loads historical data from JIRA.

**Using the demo script:**
```bash
python demo.py --project YOUR_PROJECT_KEY
```

**Using the API:**
```bash
# Start the API server
python main.py

# Trigger backfill
curl -X POST http://localhost:8000/backfill \
  -H "Content-Type: application/json" \
  -d '{"project_key": "YOUR_PROJECT_KEY"}'
```

**Using the example script:**
```bash
python examples/backfill_demo.py
```

**What happens during backfill:**
1. System queries JIRA API with JQL: `project = YOUR_PROJECT_KEY`
2. Fetches issues in batches (default: 100 per page)
3. Expands changelog for each issue
4. Normalizes data to consistent schema
5. Stores in PostgreSQL and OpenSearch
6. Updates checkpoint timestamp
7. Continues until all issues are processed

**Monitoring backfill progress:**
```bash
# Check logs
docker-compose logs -f connector

# Check database
psql -h localhost -U analytics_user -d jira_analytics -c \
  "SELECT COUNT(*) FROM issues WHERE project = 'YOUR_PROJECT_KEY';"
```

### 2. Webhook Events

Webhooks provide near-real-time updates when issues change in JIRA.

**Setup:**

1. Start the API server:
   ```bash
   python main.py
   ```

2. Configure webhook in JIRA:
   - Go to: **Settings → System → Webhooks**
   - Click **Create a Webhook**
   - Fill in:
     - **Name:** JIRA Analytics PoC
     - **URL:** `http://your-server:8000/webhook`
     - **Events:** Select:
       - ✅ `jira:issue_created`
       - ✅ `jira:issue_updated`
       - ✅ `comment_created`
       - ✅ `comment_updated`
     - **Secret:** Copy from your `.env` file (`WEBHOOK_SECRET`)

3. Test the webhook:
   - Create or update an issue in JIRA
   - Check API logs: `docker-compose logs -f connector`
   - Verify data: See [Querying Data](#querying-data)

**For local development:**

If your server is not publicly accessible, use ngrok:

```bash
# Install ngrok
brew install ngrok  # macOS
# or download from https://ngrok.com/

# Start ngrok tunnel
ngrok http 8000

# Use the ngrok URL in JIRA webhook configuration
# Example: https://abc123.ngrok.io/webhook
```

### 3. Delta Polling

Delta polling runs periodically to catch any missed webhook events.

**Configuration:**

In `.env`:
```bash
POLL_INTERVAL_MINUTES=15  # Poll every 15 minutes
```

**Manual trigger:**
```bash
curl -X POST http://localhost:8000/delta-poll
```

**How it works:**
1. Queries JIRA for issues updated since last checkpoint
2. Fetches and processes changed issues
3. Updates checkpoint timestamp
4. Runs automatically on schedule

## Signal Computation

Signals are computed metrics derived from JIRA data.

### Available Signals

1. **Cycle Time** - Time from "In Progress" to resolution
2. **Blocked Time** - Total time spent in "Blocked" status
3. **Stalled Tickets** - Issues with no updates for N days
4. **Reopen Rate** - Percentage of resolved issues that were reopened
5. **Assignee Throughput** - Issues resolved per assignee
6. **Untriaged Backlog** - Issues missing priority/labels/estimates

### Computing Signals

**Using the demo script:**
```bash
python demo.py --skip-backfill
```

**Using the API:**
```bash
curl -X POST http://localhost:8000/compute-signals
```

**Using Python:**
```python
import asyncio
from src.signals.engine import SignalsEngine
from src.storage.db import get_db

async def compute_signals():
    db = get_db()
    engine = SignalsEngine(db=db)
    results = await engine.run_all()
    print(results)

asyncio.run(compute_signals())
```

### Scheduled Computation

Signals can be computed automatically on a schedule.

**Configuration in `.env`:**
```bash
# Every 6 hours
SIGNAL_COMPUTATION_SCHEDULE=0 */6 * * *

# Every hour
SIGNAL_COMPUTATION_SCHEDULE=0 * * * *

# Daily at 2am
SIGNAL_COMPUTATION_SCHEDULE=0 2 * * *
```

## Querying Data

### Using psql

**Connect to database:**
```bash
psql -h localhost -U analytics_user -d jira_analytics
# Password: analytics_pass
```

**Useful queries:**

**1. Recent issues:**
```sql
SELECT issue_id, type, status, summary, updated_at
FROM issues
ORDER BY updated_at DESC
LIMIT 10;
```

**2. Issues by status:**
```sql
SELECT status, COUNT(*) as count
FROM issues
WHERE project = 'YOUR_PROJECT_KEY'
GROUP BY status
ORDER BY count DESC;
```

**3. Cycle time distribution:**
```sql
SELECT 
  CASE 
    WHEN value < 24 THEN '< 1 day'
    WHEN value < 72 THEN '1-3 days'
    WHEN value < 168 THEN '3-7 days'
    ELSE '> 7 days'
  END as cycle_time_bucket,
  COUNT(*) as count
FROM signals
WHERE signal_name = 'cycle_time'
GROUP BY cycle_time_bucket
ORDER BY 
  CASE cycle_time_bucket
    WHEN '< 1 day' THEN 1
    WHEN '1-3 days' THEN 2
    WHEN '3-7 days' THEN 3
    ELSE 4
  END;
```

**4. Top blocked issues:**
```sql
SELECT i.issue_id, i.summary, i.status, s.value AS blocked_hours
FROM signals s
JOIN issues i ON s.issue_id = i.issue_id
WHERE s.signal_name = 'blocked_time'
  AND s.value > 0
ORDER BY s.value DESC
LIMIT 10;
```

**5. Stalled tickets:**
```sql
SELECT i.issue_id, i.summary, i.status, i.assignee_name,
       EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled
FROM issues i
LEFT JOIN changelogs c ON i.issue_id = c.issue_id
WHERE i.resolution IS NULL
  AND i.project = 'YOUR_PROJECT_KEY'
GROUP BY i.issue_id, i.summary, i.status, i.assignee_name
HAVING MAX(c.at) < NOW() - INTERVAL '7 days'
ORDER BY days_stalled DESC;
```

**6. Assignee throughput (last 14 days):**
```sql
SELECT i.assignee_name, COUNT(*) AS resolved_count
FROM issues i
JOIN changelogs c ON i.issue_id = c.issue_id
WHERE c.field = 'status'
  AND c.to_val IN ('Done', 'Resolved', 'Closed')
  AND c.at >= NOW() - INTERVAL '14 days'
  AND i.project = 'YOUR_PROJECT_KEY'
GROUP BY i.assignee_name
ORDER BY resolved_count DESC;
```

**7. Untriaged backlog:**
```sql
SELECT issue_id, summary, status, priority,
       ARRAY_LENGTH(labels, 1) AS label_count
FROM issues
WHERE status = 'To Do'
  AND project = 'YOUR_PROJECT_KEY'
  AND (priority IS NULL OR priority = '' OR ARRAY_LENGTH(labels, 1) IS NULL)
ORDER BY created_at DESC;
```

### Using the API

**Check system status:**
```bash
curl http://localhost:8000/status
```

**Get checkpoint:**
```bash
curl http://localhost:8000/checkpoint/YOUR_PROJECT_KEY
```

**Search issues:**
```bash
curl "http://localhost:8000/search?q=bug&project=YOUR_PROJECT_KEY"
```

## Dashboard Usage

### Accessing Metabase

1. Open browser: http://localhost:3000
2. First time: Complete setup wizard
3. Connect to database (see [Metabase Setup Guide](METABASE_SETUP.md))

### Pre-built Queries

The system includes pre-built queries in `metabase_queries.json`:

1. **Top Row Metrics**
   - Untriaged issue count
   - Average cycle time (last 30 days)
   - Blocked hours per week
   - Reopen rate percentage

2. **Per-Assignee Metrics**
   - Throughput (resolved issues in last 14 days)
   - Stalled ticket count (no updates for 7+ days)

3. **Risk Indicators**
   - Issues blocked by unresolved blockers
   - Top 10 longest-blocked issues

### Creating Custom Queries

**Example: Issues by Priority**

1. In Metabase, click **New** → **Question**
2. Select **JIRA Analytics** database
3. Choose **issues** table
4. Add filters:
   - `project` = YOUR_PROJECT_KEY
   - `resolution` is null
5. Summarize: Count of rows
6. Group by: `priority`
7. Visualize as: Bar chart
8. Save to dashboard

## API Reference

### Endpoints

**GET /status**
- Returns system health and sync status
- Response: `{ "status": "healthy", "projects": [...], "last_sync": "..." }`

**GET /checkpoint/{project_key}**
- Returns last sync checkpoint for a project
- Response: `{ "project": "...", "last_updated_at": "...", "last_sync_at": "..." }`

**POST /backfill**
- Triggers backfill for a project
- Body: `{ "project_key": "YOUR_PROJECT_KEY" }`
- Response: `{ "status": "started", "project": "..." }`

**POST /webhook**
- Receives JIRA webhook events
- Headers: `X-Hub-Signature: sha256=...`
- Body: JIRA webhook payload

**POST /delta-poll**
- Triggers manual delta poll
- Response: `{ "status": "completed", "issues_processed": 42 }`

**POST /compute-signals**
- Triggers signal computation
- Optional body: `{ "project_key": "YOUR_PROJECT_KEY" }`
- Response: `{ "status": "completed", "signals": {...} }`

**GET /search**
- Searches issues in OpenSearch
- Query params:
  - `q`: Search query
  - `project`: Filter by project
  - `status`: Filter by status
  - `assignee`: Filter by assignee
  - `limit`: Max results (default: 20)
- Response: `{ "total": 42, "results": [...] }`

## Common Workflows

### Workflow 1: Initial Setup and Backfill

```bash
# 1. Configure environment
cp .env.example .env
# Edit .env with your JIRA credentials

# 2. Start services
docker-compose up -d

# 3. Run migrations
python -m src.storage.migrations migrate

# 4. Run demo
python demo.py --project YOUR_PROJECT_KEY

# 5. Access dashboard
open http://localhost:3000
```

### Workflow 2: Daily Operations

```bash
# 1. Check system status
curl http://localhost:8000/status

# 2. View recent updates
psql -h localhost -U analytics_user -d jira_analytics -c \
  "SELECT issue_id, status, updated_at FROM issues ORDER BY updated_at DESC LIMIT 10;"

# 3. Compute signals
curl -X POST http://localhost:8000/compute-signals

# 4. View dashboard
open http://localhost:3000
```

### Workflow 3: Investigating a Stalled Issue

```bash
# 1. Find stalled issues
psql -h localhost -U analytics_user -d jira_analytics

# 2. Run query
SELECT i.issue_id, i.summary, i.status, i.assignee_name,
       EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled
FROM issues i
LEFT JOIN changelogs c ON i.issue_id = c.issue_id
WHERE i.resolution IS NULL
GROUP BY i.issue_id, i.summary, i.status, i.assignee_name
HAVING MAX(c.at) < NOW() - INTERVAL '7 days'
ORDER BY days_stalled DESC
LIMIT 5;

# 3. View issue history
SELECT c.at, c.field, c.from_val, c.to_val, c.by_user_name
FROM changelogs c
WHERE c.issue_id = 'PROJECT-123'  -- Replace with actual issue
ORDER BY c.at DESC;

# 4. Check in JIRA
open https://your-domain.atlassian.net/browse/PROJECT-123
```

### Workflow 4: Analyzing Team Performance

```bash
# 1. Compute signals
curl -X POST http://localhost:8000/compute-signals

# 2. View assignee throughput
psql -h localhost -U analytics_user -d jira_analytics -c \
  "SELECT i.assignee_name, COUNT(*) AS resolved_count
   FROM issues i
   JOIN changelogs c ON i.issue_id = c.issue_id
   WHERE c.field = 'status'
     AND c.to_val IN ('Done', 'Resolved', 'Closed')
     AND c.at >= NOW() - INTERVAL '14 days'
   GROUP BY i.assignee_name
   ORDER BY resolved_count DESC;"

# 3. View average cycle time
psql -h localhost -U analytics_user -d jira_analytics -c \
  "SELECT AVG(value) AS avg_cycle_hours
   FROM signals
   WHERE signal_name = 'cycle_time'
     AND computed_at >= NOW() - INTERVAL '30 days';"

# 4. View in dashboard
open http://localhost:3000
```

### Workflow 5: Troubleshooting Data Issues

```bash
# 1. Check for missing data
psql -h localhost -U analytics_user -d jira_analytics

# 2. Count records
SELECT 
  (SELECT COUNT(*) FROM issues) AS issues,
  (SELECT COUNT(*) FROM changelogs) AS changelogs,
  (SELECT COUNT(*) FROM comments) AS comments,
  (SELECT COUNT(*) FROM signals) AS signals;

# 3. Check last sync
SELECT project, last_updated_at, last_sync_at
FROM sync_checkpoints;

# 4. Re-run backfill if needed
curl -X POST http://localhost:8000/backfill \
  -H "Content-Type: application/json" \
  -d '{"project_key": "YOUR_PROJECT_KEY"}'

# 5. Re-compute signals
curl -X POST http://localhost:8000/compute-signals
```

## Next Steps

- **Dashboard Setup:** See [Metabase Setup Guide](METABASE_SETUP.md)
- **API Details:** See [API Endpoints](API_ENDPOINTS.md)
- **Troubleshooting:** See [README.md](../README.md#troubleshooting)
- **Development:** See connector, normalizer, and signals READMEs in `src/`
