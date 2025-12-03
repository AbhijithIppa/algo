# Test Data Generators

This module provides Hypothesis strategies for generating valid test data for property-based testing of the JIRA Analytics PoC.

## Overview

The generators in `tests/generators.py` create realistic, valid test data that conforms to the system's data models. They are designed to be used with Hypothesis for property-based testing, ensuring comprehensive test coverage across a wide range of inputs.

## Available Generators

### Basic Generators

#### `generate_user()`
Generates a valid `User` object with:
- Random user ID (5-20 characters)
- Display name (3-50 characters)
- Optional email address

**Usage:**
```python
from hypothesis import given
from tests.generators import generate_user

@given(generate_user())
def test_user_processing(user):
    assert user.id is not None
    assert len(user.display_name) >= 3
```

#### `generate_changelog_entry(base_time=None)`
Generates a valid `ChangelogEntry` with:
- Timestamp (relative to base_time if provided)
- Field name (status, assignee, priority, etc.)
- From/to values appropriate for the field type
- User ID who made the change

**Usage:**
```python
from datetime import datetime
from tests.generators import generate_changelog_entry

@given(generate_changelog_entry(base_time=datetime(2024, 1, 1)))
def test_changelog_processing(entry):
    assert entry.field in ['status', 'assignee', 'priority', ...]
```

#### `generate_comment(base_time=None)`
Generates a valid `Comment` with:
- Comment ID
- Author user ID
- Creation timestamp
- Comment body (10-500 characters)

#### `generate_sprint_entry(base_time=None)`
Generates a valid `SprintEntry` with:
- Sprint ID (1-1000)
- Entry timestamp
- Optional exit timestamp (always after entry)

#### `generate_version()`
Generates a valid `Version` with:
- Version name
- Released status (boolean)
- Optional release date

#### `generate_issue_link()`
Generates a valid `IssueLink` with:
- Link type (blocks, is blocked by, relates to, etc.)
- Related issue key

### Complex Generators

#### `generate_normalized_issue()`
Generates a complete `NormalizedIssue` with all fields populated:
- Issue ID, project, type, summary, description
- Status, timestamps, reporter, assignee
- Labels, components, priority, resolution
- Changelog entries (0-10, sorted by time)
- Comments (0-5, sorted by time)
- Sprint history (0-3 entries)
- Fix versions (0-3 entries)
- Issue links (0-5 entries)

**Usage:**
```python
from tests.generators import generate_normalized_issue

@given(generate_normalized_issue())
def test_issue_storage(issue):
    store.upsert_issue(issue)
    retrieved = store.get_issue(issue.issue_id)
    assert retrieved.issue_id == issue.issue_id
```

#### `generate_issue_with_status_transitions()`
Generates a `NormalizedIssue` specifically designed for cycle time testing:
- Guaranteed to have at least one "In Progress" transition
- May have transitions to resolved states (Done/Resolved/Closed)
- All changelog entries are status changes
- Changelog is sorted chronologically

**Usage:**
```python
from tests.generators import generate_issue_with_status_transitions

@given(generate_issue_with_status_transitions())
def test_cycle_time_calculation(issue):
    cycle_time = compute_cycle_time(issue)
    # Verify cycle time calculation logic
```

#### `generate_issue_with_blocked_periods()`
Generates a `NormalizedIssue` with blocked periods for blocked time testing:
- Guaranteed to have at least one period in "Blocked" status
- Clear entry and exit transitions for blocked periods
- May have multiple blocked periods (1-3)
- Changelog is sorted chronologically

**Usage:**
```python
from tests.generators import generate_issue_with_blocked_periods

@given(generate_issue_with_blocked_periods())
def test_blocked_time_calculation(issue):
    blocked_time = compute_blocked_time(issue)
    assert blocked_time > 0  # Should have some blocked time
```

#### `generate_raw_jira_issue()`
Generates a raw JIRA API response dictionary for normalization testing:
- Matches the structure of JIRA's REST API response
- Includes all fields expected by the normalizer
- Contains nested structures (changelog, comments, etc.)
- Suitable for testing the normalization layer

**Usage:**
```python
from tests.generators import generate_raw_jira_issue
from src.normalizer import normalize_issue

@given(generate_raw_jira_issue())
def test_normalization(raw_issue):
    normalized = normalize_issue(raw_issue)
    assert normalized.issue_id == raw_issue['key']
```

#### `generate_jira_issue()`
Alias for `generate_raw_jira_issue()`, used for connector testing.

#### `generate_issue_with_timestamp()`
Generates a simple dictionary with:
- Issue ID
- Updated timestamp

Used for checkpoint and watermark testing.

## Best Practices

### 1. Use Appropriate Generators

Choose the generator that best matches your test requirements:
- Use `generate_normalized_issue()` for general storage and retrieval tests
- Use `generate_issue_with_status_transitions()` for cycle time tests
- Use `generate_issue_with_blocked_periods()` for blocked time tests
- Use `generate_raw_jira_issue()` for normalization tests

### 2. Configure Test Iterations

All property-based tests should run at least 100 iterations:

```python
from hypothesis import given, settings

@given(generate_normalized_issue())
@settings(max_examples=100)
def test_property(issue):
    # Test implementation
    pass
```

### 3. Tag Property Tests

Each property-based test should include a comment tag referencing the design document:

```python
# **Feature: jira-analytics-poc, Property 1: Issue data completeness**
@given(generate_normalized_issue())
@settings(max_examples=100)
def test_issue_data_completeness(issue):
    # Test implementation
    pass
```

### 4. Handle Edge Cases

The generators produce a wide range of valid data, including edge cases:
- Empty lists (labels, components, changelog, comments)
- None values (assignee, resolution, email)
- Minimal and maximal string lengths
- Various timestamp ranges

Ensure your code handles all these cases correctly.

### 5. Verify Invariants

Use property tests to verify invariants that should hold across all inputs:

```python
@given(generate_normalized_issue())
@settings(max_examples=100)
def test_updated_at_after_created_at(issue):
    """Verify that updated_at is always >= created_at."""
    assert issue.updated_at >= issue.created_at
```

## Generator Constraints

The generators produce constrained, valid data:

### Timestamps
- Base time range: 2020-01-01 to 2024-12-31
- Changelog entries are sorted chronologically
- Comments are sorted chronologically
- updated_at >= created_at

### Strings
- Issue IDs: Format "PROJ-{1-9999}"
- Project keys: 2-10 uppercase letters
- User IDs: 5-20 lowercase letters
- Display names: 3-50 characters (non-empty after stripping)
- Summaries: 5-100 characters (non-empty after stripping)

### Status Transitions
- Valid statuses: To Do, In Progress, Blocked, Done, Resolved, Closed
- `generate_issue_with_status_transitions()` ensures at least one "In Progress" transition
- `generate_issue_with_blocked_periods()` ensures at least one "Blocked" period with entry/exit

### Collections
- Labels: 0-5 items
- Components: 0-3 items
- Changelog: 0-10 entries (status transitions: 2-10)
- Comments: 0-5 items
- Sprint history: 0-3 entries
- Fix versions: 0-3 items
- Issue links: 0-5 items

## Testing the Generators

The generators themselves are tested in `tests/test_generators.py` to ensure they produce valid data. Run these tests with:

```bash
pytest tests/test_generators.py -v
```

## Examples

### Example 1: Testing Idempotent Storage

```python
from hypothesis import given, settings
from tests.generators import generate_normalized_issue

# **Feature: jira-analytics-poc, Property 2: Idempotent data ingestion**
@given(generate_normalized_issue())
@settings(max_examples=100)
def test_idempotent_storage(issue):
    """Verify that storing the same issue twice results in one record."""
    store.upsert_issue(issue)
    store.upsert_issue(issue)  # Store twice
    
    count = store.count_issues(issue_id=issue.issue_id)
    assert count == 1
```

### Example 2: Testing Cycle Time Calculation

```python
from hypothesis import given, settings
from tests.generators import generate_issue_with_status_transitions

# **Feature: jira-analytics-poc, Property 9: Cycle time calculation correctness**
@given(generate_issue_with_status_transitions())
@settings(max_examples=100)
def test_cycle_time_calculation(issue):
    """Verify cycle time is calculated correctly from status transitions."""
    cycle_time = signals_engine.compute_cycle_time(issue)
    
    # Find first "In Progress" and first resolved transition
    in_progress_time = next(
        (c.at for c in issue.changelog if c.to_val == 'In Progress'),
        None
    )
    done_time = next(
        (c.at for c in issue.changelog if c.to_val in ['Done', 'Resolved', 'Closed']),
        None
    )
    
    if in_progress_time and done_time:
        expected_hours = (done_time - in_progress_time).total_seconds() / 3600
        assert abs(cycle_time - expected_hours) < 0.01
    else:
        assert cycle_time is None
```

### Example 3: Testing Normalization

```python
from hypothesis import given, settings
from tests.generators import generate_raw_jira_issue
from src.normalizer import normalize_issue

# **Feature: jira-analytics-poc, Property 8: Normalization field completeness**
@given(generate_raw_jira_issue())
@settings(max_examples=100)
def test_normalization_completeness(raw_issue):
    """Verify all required fields are present after normalization."""
    normalized = normalize_issue(raw_issue)
    
    assert normalized.issue_id == raw_issue['key']
    assert normalized.project == raw_issue['fields']['project']['key']
    assert normalized.type == raw_issue['fields']['issuetype']['name']
    assert normalized.summary == raw_issue['fields']['summary']
    assert normalized.status == raw_issue['fields']['status']['name']
    assert normalized.reporter.id == raw_issue['fields']['reporter']['accountId']
```

## Troubleshooting

### Generator Produces Invalid Data

If a generator produces invalid data, check:
1. The constraints in the generator match your data model requirements
2. The Pydantic models have correct validation rules
3. The generator's filter functions are working correctly

### Tests Fail Intermittently

If property tests fail intermittently:
1. Check for race conditions or timing issues
2. Verify that the test doesn't depend on external state
3. Use Hypothesis's `@example()` decorator to add specific failing cases
4. Run with `--hypothesis-seed` to reproduce failures

### Slow Test Execution

If tests run slowly:
1. Reduce `max_examples` for development (but keep at 100 for CI)
2. Use `@settings(deadline=None)` for slow operations
3. Consider using `@settings(suppress_health_check=[HealthCheck.too_slow])`

## Contributing

When adding new generators:
1. Follow the naming convention: `generate_<type>()`
2. Use `@st.composite` decorator
3. Add docstrings explaining what the generator produces
4. Add tests in `test_generators.py`
5. Update this README with usage examples
6. Ensure generated data is valid and realistic
