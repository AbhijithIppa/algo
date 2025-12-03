# Metabase Quick Start Guide

This is a condensed guide to get your Metabase dashboard up and running quickly.

## Prerequisites

```bash
# Start all services
docker-compose up -d

# Verify services are running
docker-compose ps

# Run setup verification
python scripts/setup_metabase.py
```

## 5-Minute Setup

### Step 1: Access Metabase (1 min)

1. Open http://localhost:3000
2. Complete initial setup wizard:
   - Create admin account
   - Skip "Add your data" (we'll do this next)

### Step 2: Connect Database (1 min)

1. Click gear icon (⚙️) → Admin Settings → Databases
2. Click "Add database"
3. Enter connection details:
   - **Type**: PostgreSQL
   - **Name**: JIRA Analytics
   - **Host**: postgres (or localhost if outside Docker)
   - **Port**: 5432
   - **Database**: jira_analytics
   - **Username**: analytics_user
   - **Password**: analytics_pass
4. Click "Save"

### Step 3: Create Questions (2 min)

Use the pre-built queries from `metabase_queries.json`:

1. Click "New" → "Question" → "Native query"
2. Select "JIRA Analytics" database
3. Copy-paste SQL from the queries below
4. Add filters: `project`, `sprint`, `assignee` (all optional)
5. Save to collection "JIRA Analytics Dashboard"

**Quick Queries:**

**Untriaged Count:**
```sql
SELECT COUNT(*) AS untriaged_count
FROM issues
WHERE status = 'To Do'
  AND (priority IS NULL OR priority = '' OR ARRAY_LENGTH(labels, 1) IS NULL)
  [[AND project = {{project}}]]
  [[AND assignee_id = {{assignee}}]]
  [[AND EXISTS (
    SELECT 1 FROM issue_sprint_history ish
    WHERE ish.issue_id = issues.issue_id AND ish.sprint_id = {{sprint}}
  )]]
```

**Avg Cycle Time (30 days):**
```sql
WITH status_changes AS (
  SELECT c.issue_id,
    MIN(CASE WHEN c.field = 'status' AND c.to_val = 'In Progress' THEN c.at END) AS started_at,
    MIN(CASE WHEN c.field = 'status' AND c.to_val IN ('Done', 'Resolved', 'Closed') THEN c.at END) AS done_at
  FROM changelogs c
  INNER JOIN issues i ON c.issue_id = i.issue_id
  WHERE c.field = 'status' AND c.at >= NOW() - INTERVAL '30 days'
    [[AND i.project = {{project}}]]
    [[AND i.assignee_id = {{assignee}}]]
    [[AND EXISTS (SELECT 1 FROM issue_sprint_history ish WHERE ish.issue_id = i.issue_id AND ish.sprint_id = {{sprint}})]]
  GROUP BY c.issue_id
)
SELECT ROUND(AVG(EXTRACT(EPOCH FROM (done_at - started_at)) / 3600)::numeric, 2) AS avg_cycle_time_hours
FROM status_changes
WHERE started_at IS NOT NULL AND done_at IS NOT NULL
```

**Currently Blocked Issues:**
```sql
SELECT i.issue_id, i.summary, i.assignee_name, i.priority, i.updated_at,
  EXTRACT(DAY FROM (NOW() - i.updated_at))::integer AS days_blocked
FROM issues i
WHERE i.status = 'Blocked'
  [[AND i.project = {{project}}]]
  [[AND i.assignee_id = {{assignee}}]]
  [[AND EXISTS (SELECT 1 FROM issue_sprint_history ish WHERE ish.issue_id = i.issue_id AND ish.sprint_id = {{sprint}})]]
ORDER BY i.updated_at ASC
```

### Step 4: Create Dashboard (1 min)

1. Click "New" → "Dashboard"
2. Name: "JIRA Analytics - Team Health"
3. Add your saved questions
4. Arrange in layout:
   - Top row: 4 number cards (untriaged, cycle time, blocked hours, reopen rate)
   - Middle: 2 tables side-by-side (assignee throughput, stalled tickets)
   - Bottom: 2 tables (blocked issues, longest-blocked)
5. Add filters: Project, Sprint, Assignee
6. Connect filters to all questions
7. Save dashboard

### Step 5: Enable Auto-Refresh

1. View dashboard (not in edit mode)
2. Click refresh icon (🔄)
3. Select "5 minutes"

## Done! 🎉

Your dashboard is now live at: http://localhost:3000/dashboard/[ID]

## Troubleshooting

**No data showing?**
```bash
# Check if data exists
docker exec -it jira-analytics-postgres psql -U analytics_user -d jira_analytics -c "SELECT COUNT(*) FROM issues;"

# Run backfill if needed
curl -X POST http://localhost:8000/backfill -H "Content-Type: application/json" -d '{"project": "YOUR_PROJECT"}'
```

**Metabase not loading?**
```bash
# Check logs
docker logs jira-analytics-metabase

# Restart if needed
docker-compose restart metabase
```

**Slow queries?**
```sql
-- Add indexes (connect to database first)
CREATE INDEX IF NOT EXISTS idx_changelogs_field_at ON changelogs(field, at);
CREATE INDEX IF NOT EXISTS idx_issues_status_project ON issues(status, project);
```

## Full Documentation

For detailed instructions, see [METABASE_SETUP.md](./METABASE_SETUP.md)

## Dashboard Metrics Explained

| Metric | What It Means | Good/Bad |
|--------|---------------|----------|
| **Untriaged Count** | Issues missing priority/labels/estimates | Lower is better |
| **Avg Cycle Time** | Hours from "In Progress" to "Done" | Lower is better |
| **Blocked Hours/Week** | Average weekly time spent blocked | Lower is better |
| **Reopen Rate** | % of resolved issues reopened | Lower is better |
| **Assignee Throughput** | Issues resolved per person (14 days) | Higher is better |
| **Stalled Tickets** | Issues with no updates (7+ days) | Lower is better |
| **Blocked Issues** | Currently blocked issues | Lower is better |
| **Longest-Blocked** | Issues with most blocked time | Identify chronic blockers |

## Using Filters

**View all data:**
- Leave all filters empty

**View specific project:**
- Enter project key (e.g., "PROJ")

**View specific sprint:**
- Enter sprint ID (numeric)
- Great for sprint retrospectives

**View specific assignee:**
- Enter assignee ID or email
- Great for 1-on-1s

## Next Steps

- **Customize**: Adjust time windows, add more questions
- **Share**: Enable public links or embed in wiki
- **Alert**: Set up email alerts for critical metrics
- **Explore**: Query the `signals` table for historical trends
