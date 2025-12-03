# Dashboard Layout Reference

This document provides a visual reference for the recommended Metabase dashboard layout.

## Dashboard Structure

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    JIRA Analytics - Team Health                         │
│                                                                          │
│  Filters: [Project ▼] [Sprint ▼] [Assignee ▼]                          │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐               │
│  │ Untriaged│  │Avg Cycle │  │ Blocked  │  │  Reopen  │               │
│  │   Count  │  │   Time   │  │ Hrs/Week │  │   Rate   │               │
│  │          │  │          │  │          │  │          │               │
│  │    42    │  │ 18.5 hrs │  │  12.3    │  │  8.5%    │               │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘               │
│                                                                          │
├─────────────────────────────────────────────────────────────────────────┤
│                      Per-Assignee Metrics                                │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌─────────────────────────────┐  ┌─────────────────────────────┐      │
│  │  Assignee Throughput        │  │  Stalled Tickets            │      │
│  │  (Last 14 Days)             │  │  (7+ Days No Updates)       │      │
│  ├─────────────────────────────┤  ├─────────────────────────────┤      │
│  │ Assignee    │ Resolved      │  │ Assignee    │ Stalled       │      │
│  ├─────────────┼───────────────┤  ├─────────────┼───────────────┤      │
│  │ Alice       │ 15            │  │ Alice       │ 2             │      │
│  │ Bob         │ 12            │  │ Bob         │ 1             │      │
│  │ Charlie     │ 10            │  │ Charlie     │ 3             │      │
│  │ Diana       │ 8             │  │ Diana       │ 0             │      │
│  └─────────────┴───────────────┘  └─────────────┴───────────────┘      │
│                                                                         │
├─────────────────────────────────────────────────────────────────────────┤
│                         Risk Indicators                                 │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                         │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  Currently Blocked Issues                                         │  │
│  ├───────────────────────────────────────────────────────────────────┤  │
│  │ Issue ID │ Summary              │ Assignee │ Priority │ Days      │  │
│  ├──────────┼──────────────────────┼──────────┼──────────┼──────────-┤  │
│  │ PROJ-123 │ API integration...   │ Alice    │ High     │ 5         │  │
│  │ PROJ-456 │ Database migration...│ Bob      │ Critical │ 3         │  │
│  │ PROJ-789 │ UI component...      │ Charlie  │ Medium   │ 2         │  │
│  └──────────┴──────────────────────┴──────────┴──────────┴──────────-┘  │
│                                                                         │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  Top 10 Longest-Blocked Issues                                    │  │
│  ├───────────────────────────────────────────────────────────────────┤  │
│  │ Issue ID │ Summary        │ Status │ Assignee │ Blocked Hours    │   │
│  ├──────────┼────────────────┼────────┼──────────┼──────────────────┤   │
│  │ PROJ-111 │ Feature X...   │ Done   │ Alice    │ 120.5 (5.0 days) │   │
│  │ PROJ-222 │ Bug fix Y...   │ Done   │ Bob      │ 96.2 (4.0 days)  │   │
│  │ PROJ-333 │ Refactor Z...  │ Blocked│ Charlie  │ 72.8 (3.0 days)  │   │
│  └──────────┴────────────────┴────────┴──────────┴──────────────────┘   │
│                                                                         │
└─────────────────────────────────────────────────────────────────────────┘
```

## Component Sizes

### Top-Row Metrics (Number Cards)
- **Width**: 1/4 of dashboard width each
- **Height**: Small (single number display)
- **Visualization**: Number
- **Format**: 
  - Untriaged: Integer
  - Cycle Time: Decimal with " hours" suffix
  - Blocked Hours: Decimal with " hrs/week" suffix
  - Reopen Rate: Decimal with "%" suffix

### Per-Assignee Tables
- **Width**: 1/2 of dashboard width each (side-by-side)
- **Height**: Medium (show ~10 rows)
- **Visualization**: Table or Bar Chart
- **Sort**: 
  - Throughput: Descending by resolved count
  - Stalled: Descending by stalled count

### Risk Indicator Tables
- **Width**: Full dashboard width
- **Height**: Medium-Large (show ~10-15 rows)
- **Visualization**: Table
- **Sort**:
  - Blocked Issues: Ascending by updated_at (oldest first)
  - Longest-Blocked: Descending by blocked hours

## Color Coding (Optional)

You can add conditional formatting in Metabase:

### Top-Row Metrics
- **Untriaged Count**: 
  - Green: 0-10
  - Yellow: 11-25
  - Red: 26+
  
- **Avg Cycle Time**:
  - Green: 0-24 hours
  - Yellow: 25-48 hours
  - Red: 49+ hours

- **Blocked Hours/Week**:
  - Green: 0-5 hours
  - Yellow: 6-15 hours
  - Red: 16+ hours

- **Reopen Rate**:
  - Green: 0-5%
  - Yellow: 6-10%
  - Red: 11%+

### Risk Tables
- **Days Blocked** (Currently Blocked Issues):
  - Yellow: 1-3 days
  - Orange: 4-7 days
  - Red: 8+ days

- **Blocked Hours** (Longest-Blocked):
  - Yellow: 24-72 hours
  - Orange: 73-120 hours
  - Red: 121+ hours

## Filter Behavior

All filters are **optional** and work together:

| Filter Combination | Result |
|-------------------|--------|
| None | All data across all projects, sprints, and assignees |
| Project only | All data for that project |
| Sprint only | All data for issues in that sprint |
| Assignee only | All data for that assignee |
| Project + Sprint | Data for that project in that sprint |
| Project + Assignee | Data for that assignee in that project |
| Sprint + Assignee | Data for that assignee in that sprint |
| All three | Data for that assignee in that project and sprint |

## Auto-Refresh Settings

Recommended refresh intervals by use case:

| Use Case | Refresh Interval | Reason |
|----------|-----------------|--------|
| **Live monitoring** | 1-5 minutes | Near real-time updates for active sprints |
| **Daily standup** | 10-15 minutes | Fresh data without excessive load |
| **Weekly review** | 30-60 minutes | Historical analysis, less frequent updates needed |
| **Executive dashboard** | Manual only | On-demand viewing, no auto-refresh needed |

## Mobile Layout

For mobile viewing, Metabase automatically stacks components vertically:

```
┌─────────────────┐
│ Filters         │
├─────────────────┤
│ Untriaged       │
├─────────────────┤
│ Avg Cycle Time  │
├─────────────────┤
│ Blocked Hrs/Wk  │
├─────────────────┤
│ Reopen Rate     │
├─────────────────┤
│ Assignee        │
│ Throughput      │
├─────────────────┤
│ Stalled Tickets │
├─────────────────┤
│ Blocked Issues  │
├─────────────────┤
│ Longest-Blocked │
└─────────────────┘
```

## Customization Tips

### Adding More Metrics

To add custom metrics:

1. Create a new question in Metabase
2. Use the dashboard query API or write custom SQL
3. Add to dashboard in appropriate section
4. Connect to existing filters

### Changing Time Windows

Default time windows:
- Cycle Time: 30 days
- Blocked Hours: 30 days (converted to per-week)
- Reopen Rate: 30 days
- Throughput: 14 days
- Stalled: 7 days threshold

To change, modify the SQL queries:
- Replace `INTERVAL '30 days'` with desired window
- Update question name to reflect new window

### Adding Drill-Down

Enable drill-down in Metabase:

1. Click on a metric (e.g., "Untriaged Count")
2. Configure "Click behavior"
3. Link to filtered view or detailed table
4. Example: Click untriaged count → Show list of untriaged issues

## Export and Sharing

### Export Dashboard
- Click "..." menu → "Export as PDF"
- Useful for reports and presentations

### Share Dashboard
- Click share icon → "Public link"
- Enable embedding for wikis/portals
- Set up email subscriptions for regular reports

### Embed Code
```html
<iframe
  src="http://localhost:3000/public/dashboard/HASH"
  frameborder="0"
  width="100%"
  height="800"
  allowtransparency
></iframe>
```

## Accessibility

Ensure dashboard is accessible:

- Use high-contrast colors
- Add descriptive titles to all questions
- Include units in metric names
- Use clear, readable fonts
- Test with screen readers if needed

## Performance Optimization

For large datasets:

1. **Add database indexes** (see METABASE_SETUP.md)
2. **Increase cache TTL** in Metabase settings
3. **Use materialized views** for complex queries
4. **Limit result sets** with TOP/LIMIT clauses
5. **Schedule pre-computation** of expensive metrics

## Troubleshooting Layout

**Cards not aligning?**
- Use grid snap in edit mode
- Set all cards to same height in each row

**Filters not showing?**
- Ensure filters are connected to questions
- Check parameter names match SQL placeholders

**Mobile view broken?**
- Avoid fixed widths
- Test on actual mobile device
- Use Metabase mobile app for best experience

## Next Steps

- Review [METABASE_SETUP.md](./METABASE_SETUP.md) for detailed setup
- See [METABASE_QUICK_START.md](./METABASE_QUICK_START.md) for 5-minute setup
- Explore [Dashboard Queries API](../src/dashboard/README.md) for programmatic access
