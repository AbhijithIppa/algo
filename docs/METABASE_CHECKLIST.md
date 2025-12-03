# Metabase Dashboard Setup Checklist

Use this checklist to ensure your Metabase dashboard is properly configured.

## Pre-Setup Verification

- [ ] Docker and Docker Compose installed
- [ ] PostgreSQL container running (`docker-compose ps`)
- [ ] Metabase container running (`docker-compose ps`)
- [ ] Database populated with JIRA data (run backfill if needed)
- [ ] Run verification script: `python scripts/setup_metabase.py`

## Initial Metabase Configuration

- [ ] Access Metabase at http://localhost:3000
- [ ] Complete setup wizard
  - [ ] Create admin account
  - [ ] Set language preference
  - [ ] Choose usage data sharing preference

## Database Connection

- [ ] Navigate to Admin Settings → Databases
- [ ] Click "Add database"
- [ ] Configure connection:
  - [ ] Type: PostgreSQL
  - [ ] Name: JIRA Analytics
  - [ ] Host: postgres (or localhost)
  - [ ] Port: 5432
  - [ ] Database: jira_analytics
  - [ ] Username: analytics_user
  - [ ] Password: analytics_pass
- [ ] Click "Save"
- [ ] Verify connection successful
- [ ] Confirm tables are visible (issues, changelogs, comments, etc.)

## Create Collection

- [ ] Click "New" → "Collection"
- [ ] Name: "JIRA Analytics Dashboard"
- [ ] Set permissions (optional)
- [ ] Save collection

## Create Questions - Top Row Metrics

### Question 1: Untriaged Issue Count
- [ ] Create new native query
- [ ] Select "JIRA Analytics" database
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee (all optional)
- [ ] Name: "Untriaged Issue Count"
- [ ] Visualization: Number
- [ ] Save to "JIRA Analytics Dashboard" collection

### Question 2: Average Cycle Time
- [ ] Create new native query
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee
- [ ] Name: "Average Cycle Time (30 Days)"
- [ ] Visualization: Number
- [ ] Format: Add " hours" suffix
- [ ] Save to collection

### Question 3: Blocked Hours Per Week
- [ ] Create new native query
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee
- [ ] Name: "Blocked Hours Per Week"
- [ ] Visualization: Number
- [ ] Format: Add " hrs/week" suffix
- [ ] Save to collection

### Question 4: Reopen Rate
- [ ] Create new native query
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee
- [ ] Name: "Reopen Rate"
- [ ] Visualization: Number
- [ ] Format: Add "%" suffix
- [ ] Save to collection

## Create Questions - Per-Assignee Metrics

### Question 5: Assignee Throughput
- [ ] Create new native query
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee
- [ ] Name: "Assignee Throughput (14 Days)"
- [ ] Visualization: Table or Bar chart
- [ ] Save to collection

### Question 6: Stalled Tickets by Assignee
- [ ] Create new native query
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee
- [ ] Name: "Stalled Tickets by Assignee"
- [ ] Visualization: Table or Bar chart
- [ ] Save to collection

## Create Questions - Risk Metrics

### Question 7: Currently Blocked Issues
- [ ] Create new native query
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee
- [ ] Name: "Currently Blocked Issues"
- [ ] Visualization: Table
- [ ] Save to collection

### Question 8: Top 10 Longest-Blocked Issues
- [ ] Create new native query
- [ ] Paste SQL from documentation
- [ ] Add filters: project, sprint, assignee
- [ ] Name: "Top 10 Longest-Blocked Issues"
- [ ] Visualization: Table
- [ ] Save to collection

## Create Dashboard

- [ ] Click "New" → "Dashboard"
- [ ] Name: "JIRA Analytics - Team Health"
- [ ] Description: "Real-time engineering metrics and workflow health indicators"
- [ ] Collection: "JIRA Analytics Dashboard"
- [ ] Click "Create"

## Add Questions to Dashboard

### Top Row
- [ ] Add "Untriaged Issue Count"
  - [ ] Resize to 1/4 width
  - [ ] Position: Top-left
- [ ] Add "Average Cycle Time (30 Days)"
  - [ ] Resize to 1/4 width
  - [ ] Position: Top, second from left
- [ ] Add "Blocked Hours Per Week"
  - [ ] Resize to 1/4 width
  - [ ] Position: Top, third from left
- [ ] Add "Reopen Rate"
  - [ ] Resize to 1/4 width
  - [ ] Position: Top-right

### Per-Assignee Section
- [ ] Add section heading: "Per-Assignee Metrics"
- [ ] Add "Assignee Throughput (14 Days)"
  - [ ] Resize to 1/2 width
  - [ ] Position: Left side
- [ ] Add "Stalled Tickets by Assignee"
  - [ ] Resize to 1/2 width
  - [ ] Position: Right side (next to throughput)

### Risk Section
- [ ] Add section heading: "Risk Indicators"
- [ ] Add "Currently Blocked Issues"
  - [ ] Resize to full width
- [ ] Add "Top 10 Longest-Blocked Issues"
  - [ ] Resize to full width

## Configure Dashboard Filters

- [ ] Click "Edit dashboard"
- [ ] Add "Project" filter
  - [ ] Type: Text or Category
  - [ ] Name: "Project"
  - [ ] Connect to all questions → `project` parameter
  - [ ] Make optional
- [ ] Add "Sprint" filter
  - [ ] Type: Number
  - [ ] Name: "Sprint ID"
  - [ ] Connect to all questions → `sprint` parameter
  - [ ] Make optional
- [ ] Add "Assignee" filter
  - [ ] Type: Text or Category
  - [ ] Name: "Assignee"
  - [ ] Connect to all questions → `assignee` parameter
  - [ ] Make optional
- [ ] Position filters at top of dashboard
- [ ] Arrange horizontally: Project | Sprint | Assignee
- [ ] Save dashboard

## Configure Auto-Refresh

- [ ] Exit edit mode (view dashboard)
- [ ] Click refresh icon (🔄) in top right
- [ ] Select refresh interval: 5 minutes (recommended)
- [ ] Verify auto-refresh is enabled

## Optional Enhancements

### Color Coding
- [ ] Add conditional formatting to top-row metrics
  - [ ] Untriaged: Green (0-10), Yellow (11-25), Red (26+)
  - [ ] Cycle Time: Green (0-24h), Yellow (25-48h), Red (49+h)
  - [ ] Blocked Hours: Green (0-5), Yellow (6-15), Red (16+)
  - [ ] Reopen Rate: Green (0-5%), Yellow (6-10%), Red (11%+)

### Performance Optimization
- [ ] Add database indexes (see METABASE_SETUP.md)
- [ ] Adjust cache TTL in Admin Settings
- [ ] Test query performance

### Sharing
- [ ] Enable public link (if needed)
- [ ] Set up email subscriptions (if needed)
- [ ] Configure embedding (if needed)

## Testing

### Test Without Filters
- [ ] View dashboard with no filters applied
- [ ] Verify all metrics display correctly
- [ ] Check that data makes sense

### Test With Project Filter
- [ ] Select a project from dropdown
- [ ] Verify all metrics update
- [ ] Confirm data is scoped to selected project

### Test With Sprint Filter
- [ ] Select a sprint ID
- [ ] Verify all metrics update
- [ ] Confirm data is scoped to selected sprint

### Test With Assignee Filter
- [ ] Select an assignee
- [ ] Verify all metrics update
- [ ] Confirm data is scoped to selected assignee

### Test Combined Filters
- [ ] Apply multiple filters together
- [ ] Verify metrics update correctly
- [ ] Test edge cases (no data for filter combination)

### Test Auto-Refresh
- [ ] Wait for refresh interval
- [ ] Verify dashboard updates automatically
- [ ] Check that filters persist after refresh

## Troubleshooting

If you encounter issues, check:

- [ ] Database connection is active
- [ ] Data exists in tables (`SELECT COUNT(*) FROM issues`)
- [ ] Filters are properly connected to questions
- [ ] Parameter names match SQL placeholders
- [ ] Metabase logs for errors (`docker logs jira-analytics-metabase`)

## Documentation

- [ ] Bookmark dashboard URL
- [ ] Share dashboard link with team
- [ ] Document any customizations made
- [ ] Add dashboard to team wiki/documentation

## Maintenance

Set up regular maintenance tasks:

- [ ] Weekly: Review dashboard metrics
- [ ] Monthly: Check query performance
- [ ] Quarterly: Update time windows if needed
- [ ] As needed: Add new questions/metrics

## Success Criteria

Your dashboard is ready when:

- [ ] All 8 questions are created and working
- [ ] Dashboard displays all metrics correctly
- [ ] Filters work as expected
- [ ] Auto-refresh is configured
- [ ] Team can access and use the dashboard
- [ ] Performance is acceptable (queries < 5 seconds)

## Next Steps

After completing this checklist:

1. Train team members on dashboard usage
2. Schedule regular dashboard reviews
3. Gather feedback for improvements
4. Consider adding custom metrics
5. Integrate with team workflows (standups, retrospectives)

## Support

For help:
- See [METABASE_SETUP.md](./METABASE_SETUP.md) for detailed instructions
- See [METABASE_QUICK_START.md](./METABASE_QUICK_START.md) for quick reference
- See [DASHBOARD_LAYOUT.md](./DASHBOARD_LAYOUT.md) for layout guidance
- Check Metabase documentation: https://www.metabase.com/docs/
