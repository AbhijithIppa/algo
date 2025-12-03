# Metabase Dashboard Setup Guide

This guide walks you through setting up Metabase dashboards for the JIRA Analytics PoC, including database connection, question creation, and dashboard assembly.

## Prerequisites

- Docker Compose services running (`docker-compose up -d`)
- PostgreSQL database populated with JIRA data
- Metabase accessible at http://localhost:3000

## Table of Contents

1. [Initial Metabase Setup](#initial-metabase-setup)
2. [Connect to Analytics Database](#connect-to-analytics-database)
3. [Create Dashboard Questions](#create-dashboard-questions)
4. [Assemble the Dashboard](#assemble-the-dashboard)
5. [Configure Filters and Auto-Refresh](#configure-filters-and-auto-refresh)

---

## Initial Metabase Setup

### First-Time Configuration

1. **Access Metabase**
   - Open your browser and navigate to http://localhost:3000
   - Wait for Metabase to initialize (first startup may take 1-2 minutes)

2. **Complete Setup Wizard**
   - **Language**: Select your preferred language
   - **Account**: Create an admin account
     - Email: your-email@example.com
     - Password: (choose a secure password)
     - First Name: Your Name
     - Last Name: Your Last Name
   - **Usage Data**: Choose whether to share anonymous usage data
   - Click "Next"

---

## Connect to Analytics Database

### Add PostgreSQL Data Source

1. **Navigate to Admin Settings**
   - Click the gear icon (⚙️) in the top right
   - Select "Admin Settings"
   - Click "Databases" in the left sidebar

2. **Add Database Connection**
   - Click "Add database" button
   - Configure the connection:
     - **Database type**: PostgreSQL
     - **Name**: JIRA Analytics
     - **Host**: postgres (or localhost if running Metabase outside Docker)
     - **Port**: 5432
     - **Database name**: jira_analytics
     - **Username**: analytics_user
     - **Password**: analytics_pass
   - Click "Save"

3. **Verify Connection**
   - Metabase will automatically scan the database schema
   - You should see tables: issues, changelogs, comments, sprints, issue_sprint_history, signals, sync_checkpoints
   - Click "Exit admin" to return to the main interface

---

## Create Dashboard Questions

### Top-Row Metrics

#### 1. Untriaged Issue Count

**SQL Query:**
```sql
SELECT 
  COUNT(*) AS untriaged_count
FROM issues
WHERE status = 'To Do'
  AND (
    priority IS NULL 
    OR priority = '' 
    OR ARRAY_LENGTH(labels, 1) IS NULL
  )
  [[AND project = {{project}}]]
  [[AND assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = issues.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
```

**Setup:**
- Click "New" → "Question" → "Native query"
- Select "JIRA Analytics" database
- Paste the SQL query
- Add filters:
  - `project`: Field filter → Text → Optional
  - `assignee`: Field filter → Text → Optional
  - `sprint`: Field filter → Number → Optional
- Name: "Untriaged Issue Count"
- Visualization: Number
- Save to collection: "JIRA Analytics Dashboard"

---

#### 2. Average Cycle Time (Last 30 Days)

**SQL Query:**
```sql
WITH status_changes AS (
  SELECT 
    c.issue_id,
    MIN(CASE WHEN c.field = 'status' AND c.to_val = 'In Progress' THEN c.at END) AS started_at,
    MIN(CASE WHEN c.field = 'status' AND c.to_val IN ('Done', 'Resolved', 'Closed') THEN c.at END) AS done_at
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
  GROUP BY c.issue_id
)
SELECT 
  ROUND(AVG(EXTRACT(EPOCH FROM (done_at - started_at)) / 3600)::numeric, 2) AS avg_cycle_time_hours
FROM status_changes
WHERE started_at IS NOT NULL AND done_at IS NOT NULL
```

**Setup:**
- Create as Native query
- Add same filters as above
- Name: "Average Cycle Time (30 Days)"
- Visualization: Number
- Format: Add " hours" suffix
- Save to collection

---

#### 3. Blocked Hours Per Week

**SQL Query:**
```sql
WITH status_periods AS (
  SELECT 
    c.issue_id,
    c.at AS start_time,
    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
    c.to_val AS status
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
)
SELECT 
  ROUND(
    (COALESCE(
      SUM(EXTRACT(EPOCH FROM (COALESCE(end_time, NOW()) - start_time)) / 3600),
      0
    ) / (30.0 / 7.0))::numeric,
    2
  ) AS blocked_hours_per_week
FROM status_periods
WHERE status = 'Blocked'
```

**Setup:**
- Create as Native query
- Add same filters
- Name: "Blocked Hours Per Week"
- Visualization: Number
- Format: Add " hrs/week" suffix
- Save to collection

---

#### 4. Reopen Rate Percentage

**SQL Query:**
```sql
WITH reopened AS (
  SELECT DISTINCT c.issue_id
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.from_val IN ('Done', 'Resolved', 'Closed')
    AND c.to_val NOT IN ('Done', 'Resolved', 'Closed')
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
),
resolved AS (
  SELECT DISTINCT c.issue_id
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    AND c.to_val IN ('Done', 'Resolved', 'Closed')
    AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
)
SELECT 
  ROUND(
    (COUNT(DISTINCT r.issue_id)::FLOAT / NULLIF(COUNT(DISTINCT res.issue_id), 0)) * 100,
    2
  ) AS reopen_rate_pct
FROM resolved res
LEFT JOIN reopened r ON res.issue_id = r.issue_id
```

**Setup:**
- Create as Native query
- Add same filters
- Name: "Reopen Rate"
- Visualization: Number
- Format: Add "%" suffix
- Save to collection

---

### Per-Assignee Metrics

#### 5. Assignee Throughput (Last 14 Days)

**SQL Query:**
```sql
SELECT 
  i.assignee_id,
  i.assignee_name,
  COUNT(*) AS resolved_count
FROM issues i
INNER JOIN changelogs c ON i.issue_id = c.issue_id
WHERE c.field = 'status'
  AND c.to_val IN ('Done', 'Resolved', 'Closed')
  AND c.at >= NOW() - INTERVAL '14 days'
  [[AND i.project = {{project}}]]
  [[AND i.assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = i.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
GROUP BY i.assignee_id, i.assignee_name
ORDER BY resolved_count DESC
```

**Setup:**
- Create as Native query
- Add same filters
- Name: "Assignee Throughput (14 Days)"
- Visualization: Table or Bar chart
- Save to collection

---

#### 6. Stalled Tickets by Assignee

**SQL Query:**
```sql
SELECT 
  i.assignee_id,
  i.assignee_name,
  COUNT(*) AS stalled_count
FROM issues i
LEFT JOIN changelogs c ON i.issue_id = c.issue_id
WHERE i.resolution IS NULL
  [[AND i.project = {{project}}]]
  [[AND i.assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = i.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
GROUP BY i.issue_id, i.assignee_id, i.assignee_name
HAVING MAX(c.at) < NOW() - INTERVAL '7 days'
GROUP BY i.assignee_id, i.assignee_name
ORDER BY stalled_count DESC
```

**Setup:**
- Create as Native query
- Add same filters
- Name: "Stalled Tickets by Assignee"
- Visualization: Table or Bar chart
- Save to collection

---

### Risk Metrics

#### 7. Currently Blocked Issues

**SQL Query:**
```sql
SELECT 
  i.issue_id,
  i.summary,
  i.assignee_name,
  i.priority,
  i.updated_at,
  EXTRACT(DAY FROM (NOW() - i.updated_at))::integer AS days_blocked
FROM issues i
WHERE i.status = 'Blocked'
  [[AND i.project = {{project}}]]
  [[AND i.assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = i.issue_id
      AND ish.sprint_id = {{sprint}}
  )]]
ORDER BY i.updated_at ASC
```

**Setup:**
- Create as Native query
- Add same filters
- Name: "Currently Blocked Issues"
- Visualization: Table
- Save to collection

---

#### 8. Top 10 Longest-Blocked Issues

**SQL Query:**
```sql
WITH status_periods AS (
  SELECT 
    c.issue_id,
    c.at AS start_time,
    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
    c.to_val AS status
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (
      SELECT 1 FROM issue_sprint_history ish
      WHERE ish.issue_id = i.issue_id
        AND ish.sprint_id = {{sprint}}
    )]]
),
blocked_times AS (
  SELECT 
    issue_id,
    SUM(EXTRACT(EPOCH FROM (COALESCE(end_time, NOW()) - start_time)) / 3600) AS total_blocked_hours
  FROM status_periods
  WHERE status = 'Blocked'
  GROUP BY issue_id
)
SELECT 
  i.issue_id,
  i.summary,
  i.status,
  i.assignee_name,
  i.priority,
  ROUND(bt.total_blocked_hours::numeric, 2) AS total_blocked_hours,
  ROUND((bt.total_blocked_hours / 24.0)::numeric, 1) AS total_blocked_days
FROM blocked_times bt
INNER JOIN issues i ON bt.issue_id = i.issue_id
ORDER BY bt.total_blocked_hours DESC
LIMIT 10
```

**Setup:**
- Create as Native query
- Add same filters
- Name: "Top 10 Longest-Blocked Issues"
- Visualization: Table
- Save to collection

---

## Assemble the Dashboard

### Create Main Dashboard

1. **Create New Dashboard**
   - Click "New" → "Dashboard"
   - Name: "JIRA Analytics - Team Health"
   - Description: "Real-time engineering metrics and workflow health indicators"
   - Collection: "JIRA Analytics Dashboard"
   - Click "Create"

2. **Add Top-Row Metrics**
   - Click "Add a question"
   - Select "Untriaged Issue Count"
   - Resize to 1/4 width
   - Position at top-left
   - Repeat for:
     - "Average Cycle Time (30 Days)" - top, second position
     - "Blocked Hours Per Week" - top, third position
     - "Reopen Rate" - top, fourth position

3. **Add Per-Assignee Section**
   - Add section heading: "Per-Assignee Metrics"
   - Add "Assignee Throughput (14 Days)"
   - Resize to 1/2 width
   - Add "Stalled Tickets by Assignee"
   - Resize to 1/2 width
   - Position side-by-side

4. **Add Risk Metrics Section**
   - Add section heading: "Risk Indicators"
   - Add "Currently Blocked Issues"
   - Resize to full width
   - Add "Top 10 Longest-Blocked Issues"
   - Resize to full width

5. **Save Dashboard**
   - Click "Save" in the top right

---

## Configure Filters and Auto-Refresh

### Add Dashboard Filters

1. **Add Filter Controls**
   - Click "Edit dashboard"
   - Click "Add a filter" dropdown
   - Add three filters:

   **Project Filter:**
   - Type: Text or Category
   - Name: "Project"
   - Connect to all questions → `project` parameter
   - Make optional
   - Default: (none)

   **Sprint Filter:**
   - Type: Number
   - Name: "Sprint ID"
   - Connect to all questions → `sprint` parameter
   - Make optional
   - Default: (none)

   **Assignee Filter:**
   - Type: Text or Category
   - Name: "Assignee"
   - Connect to all questions → `assignee` parameter
   - Make optional
   - Default: (none)

2. **Position Filters**
   - Drag filters to top of dashboard
   - Arrange horizontally: Project | Sprint | Assignee

3. **Save Dashboard**
   - Click "Save" in the top right

### Configure Auto-Refresh

1. **Enable Auto-Refresh**
   - While viewing the dashboard (not in edit mode)
   - Click the refresh icon (🔄) in the top right
   - Select refresh interval:
     - **Recommended**: 5 minutes (for near-real-time updates)
     - Options: 1 min, 5 min, 10 min, 15 min, 30 min, 60 min
   - Auto-refresh will now run in the background

2. **Cache Configuration (Optional)**
   - Go to Admin Settings → Databases → JIRA Analytics
   - Scroll to "Advanced options"
   - Set "Cache TTL multiplier": 1 (default)
   - This controls how long query results are cached

---

## Dashboard Usage

### Viewing Metrics

**Without Filters:**
- Dashboard shows metrics across all projects, sprints, and assignees
- Useful for organization-wide view

**With Project Filter:**
- Enter project key (e.g., "PROJ")
- All metrics scope to that project only

**With Sprint Filter:**
- Enter sprint ID (numeric)
- All metrics scope to issues in that sprint
- Useful for sprint retrospectives

**With Assignee Filter:**
- Enter assignee ID or email
- All metrics scope to that assignee's work
- Useful for 1-on-1s and performance reviews

### Interpreting Metrics

**Top-Row Metrics:**
- **Untriaged Count**: Higher = more backlog grooming needed
- **Avg Cycle Time**: Lower = faster delivery
- **Blocked Hours/Week**: Lower = fewer impediments
- **Reopen Rate**: Lower = better quality/fewer regressions

**Per-Assignee Metrics:**
- **Throughput**: Higher = more productive
- **Stalled Count**: Lower = better work-in-progress management

**Risk Metrics:**
- **Blocked Issues**: Immediate attention needed
- **Longest-Blocked**: Chronic impediments to resolve

---

## Troubleshooting

### Dashboard Not Loading

**Check Database Connection:**
```bash
docker exec -it jira-analytics-postgres psql -U analytics_user -d jira_analytics -c "SELECT COUNT(*) FROM issues;"
```

**Check Metabase Logs:**
```bash
docker logs jira-analytics-metabase
```

### No Data Showing

**Verify Data Exists:**
```bash
docker exec -it jira-analytics-postgres psql -U analytics_user -d jira_analytics
```

```sql
-- Check issue count
SELECT COUNT(*) FROM issues;

-- Check changelog count
SELECT COUNT(*) FROM changelogs;

-- Check date ranges
SELECT MIN(created_at), MAX(created_at) FROM issues;
```

**Run Backfill:**
```bash
# If no data exists, run backfill
curl -X POST http://localhost:8000/backfill \
  -H "Content-Type: application/json" \
  -d '{"project": "YOUR_PROJECT_KEY"}'
```

### Filters Not Working

**Check Parameter Names:**
- Ensure filter parameter names match SQL query placeholders
- Parameter names are case-sensitive
- Format: `{{parameter_name}}`

**Reconnect Filters:**
- Edit dashboard
- Click filter → "Edit"
- Re-map to question parameters
- Save

### Slow Query Performance

**Add Indexes:**
```sql
-- Connect to database
docker exec -it jira-analytics-postgres psql -U analytics_user -d jira_analytics

-- Add missing indexes
CREATE INDEX IF NOT EXISTS idx_changelogs_field_at ON changelogs(field, at);
CREATE INDEX IF NOT EXISTS idx_issues_status_project ON issues(status, project);
CREATE INDEX IF NOT EXISTS idx_issue_sprint_history_sprint ON issue_sprint_history(sprint_id);
```

**Adjust Cache TTL:**
- Admin Settings → Databases → JIRA Analytics
- Increase "Cache TTL multiplier" to 10 or higher
- Queries will be cached longer, reducing database load

---

## Advanced Configuration

### Custom Questions

You can create additional questions using the dashboard query API:

**Python Example:**
```python
from src.dashboard.queries import DashboardQueries

# Initialize
queries = DashboardQueries()

# Get top-row metrics
metrics = queries.get_top_row_metrics(
    project="PROJ",
    sprint_id=123,
    window_days=30
)

# Get per-assignee metrics
assignee_metrics = queries.get_per_assignee_metrics(
    project="PROJ",
    throughput_window_days=14,
    stalled_days_threshold=7
)

# Get risk metrics
risk_metrics = queries.get_risk_metrics(
    project="PROJ",
    limit=10
)
```

### Embedding Dashboards

To embed dashboards in other applications:

1. **Enable Public Sharing**
   - Open dashboard
   - Click share icon (🔗)
   - Enable "Public link"
   - Copy embed URL

2. **Use in iframe**
   ```html
   <iframe
     src="http://localhost:3000/public/dashboard/YOUR_HASH"
     frameborder="0"
     width="100%"
     height="800"
     allowtransparency
   ></iframe>
   ```

---

## Next Steps

- **Customize Visualizations**: Experiment with different chart types
- **Add Alerts**: Set up email alerts for critical metrics
- **Create Collections**: Organize questions by team or project
- **Schedule Reports**: Email dashboard snapshots on a schedule
- **Explore Signals**: Query the `signals` table for historical trends

For more information, see:
- [Metabase Documentation](https://www.metabase.com/docs/latest/)
- [Dashboard Queries API](../src/dashboard/README.md)
- [JIRA Analytics PoC README](../README.md)
