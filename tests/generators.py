"""
Test data generators for property-based testing.

This module provides Hypothesis strategies for generating valid test data
for JIRA analytics components including issues, changelogs, comments, and users.
"""

from hypothesis import strategies as st
from datetime import datetime, timedelta
from typing import Optional
from src.normalizer.models import (
    User,
    ChangelogEntry,
    Comment,
    SprintEntry,
    Version,
    IssueLink,
    NormalizedIssue
)


# ============================================================================
# Basic Generators
# ============================================================================

@st.composite
def generate_user(draw) -> User:
    """
    Generate a valid User object.
    
    Returns:
        User with random but valid id, display_name, and optional email
    """
    user_id = draw(st.text(
        alphabet=st.characters(min_codepoint=97, max_codepoint=122),
        min_size=5,
        max_size=20
    ))
    display_name = draw(st.text(
        alphabet=st.characters(whitelist_categories=('Lu', 'Ll', 'Nd'), whitelist_characters=' '),
        min_size=3,
        max_size=50
    ).filter(lambda x: x.strip() != ''))
    
    # Generate email optionally
    email = draw(st.one_of(
        st.none(),
        st.emails()
    ))
    
    return User(
        id=user_id,
        display_name=display_name,
        email=email
    )


@st.composite
def generate_changelog_entry(draw, base_time: Optional[datetime] = None) -> ChangelogEntry:
    """
    Generate a valid ChangelogEntry.
    
    Args:
        base_time: Optional base timestamp for the entry
        
    Returns:
        ChangelogEntry with random but valid field changes
    """
    if base_time is None:
        base_time = datetime(2024, 1, 1)
    
    # Generate timestamp relative to base_time
    hours_offset = draw(st.integers(min_value=0, max_value=720))  # Up to 30 days
    timestamp = base_time + timedelta(hours=hours_offset)
    
    field = draw(st.sampled_from([
        'status', 'assignee', 'priority', 'labels', 'resolution',
        'Sprint', 'Fix Version', 'description', 'summary'
    ]))
    
    # Generate appropriate from/to values based on field
    if field == 'status':
        from_val = draw(st.one_of(
            st.none(),
            st.sampled_from(['To Do', 'In Progress', 'Blocked', 'Done', 'Resolved', 'Closed'])
        ))
        to_val = draw(st.sampled_from(['To Do', 'In Progress', 'Blocked', 'Done', 'Resolved', 'Closed']))
    elif field == 'priority':
        from_val = draw(st.one_of(st.none(), st.sampled_from(['Low', 'Medium', 'High', 'Critical'])))
        to_val = draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical']))
    else:
        from_val = draw(st.one_of(st.none(), st.text(min_size=0, max_size=50)))
        to_val = draw(st.one_of(st.none(), st.text(min_size=0, max_size=50)))
    
    by_user = draw(st.text(
        alphabet=st.characters(min_codepoint=97, max_codepoint=122),
        min_size=5,
        max_size=20
    ))
    
    return ChangelogEntry(
        at=timestamp,
        field=field,
        from_val=from_val,
        to_val=to_val,
        by=by_user
    )


@st.composite
def generate_comment(draw, base_time: Optional[datetime] = None) -> Comment:
    """
    Generate a valid Comment.
    
    Args:
        base_time: Optional base timestamp for the comment
        
    Returns:
        Comment with random but valid content
    """
    if base_time is None:
        base_time = datetime(2024, 1, 1)
    
    hours_offset = draw(st.integers(min_value=0, max_value=720))
    created = base_time + timedelta(hours=hours_offset)
    
    comment_id = draw(st.text(
        alphabet=st.characters(min_codepoint=48, max_codepoint=122),
        min_size=5,
        max_size=20
    ))
    
    author = draw(st.text(
        alphabet=st.characters(min_codepoint=97, max_codepoint=122),
        min_size=5,
        max_size=20
    ))
    
    body = draw(st.text(min_size=10, max_size=500))
    
    return Comment(
        id=comment_id,
        author=author,
        created=created,
        body=body
    )


@st.composite
def generate_sprint_entry(draw, base_time: Optional[datetime] = None) -> SprintEntry:
    """
    Generate a valid SprintEntry.
    
    Args:
        base_time: Optional base timestamp
        
    Returns:
        SprintEntry with random but valid sprint association
    """
    if base_time is None:
        base_time = datetime(2024, 1, 1)
    
    sprint_id = draw(st.integers(min_value=1, max_value=1000))
    
    hours_offset = draw(st.integers(min_value=0, max_value=720))
    entered_at = base_time + timedelta(hours=hours_offset)
    
    # Optionally generate left_at timestamp after entered_at
    left_at = draw(st.one_of(
        st.none(),
        st.integers(min_value=1, max_value=336).map(lambda h: entered_at + timedelta(hours=h))
    ))
    
    return SprintEntry(
        sprint_id=sprint_id,
        entered_at=entered_at,
        left_at=left_at
    )


@st.composite
def generate_version(draw) -> Version:
    """Generate a valid Version."""
    name = draw(st.text(min_size=1, max_size=50).filter(lambda x: x.strip() != ''))
    released = draw(st.booleans())
    release_date = draw(st.one_of(
        st.none(),
        st.dates(min_value=datetime(2020, 1, 1).date()).map(lambda d: d.isoformat())
    ))
    
    return Version(
        name=name,
        released=released,
        release_date=release_date
    )


@st.composite
def generate_issue_link(draw) -> IssueLink:
    """Generate a valid IssueLink."""
    link_type = draw(st.sampled_from([
        'blocks', 'is blocked by', 'relates to', 'duplicates', 'is duplicated by'
    ]))
    
    issue_key = f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}"
    
    return IssueLink(
        type=link_type,
        issue_key=issue_key
    )


# ============================================================================
# Complex Generators
# ============================================================================

@st.composite
def generate_normalized_issue(draw) -> NormalizedIssue:
    """
    Generate a valid NormalizedIssue with all fields populated.
    
    Returns:
        NormalizedIssue with random but valid data
    """
    base_time = draw(st.datetimes(
        min_value=datetime(2020, 1, 1),
        max_value=datetime(2024, 12, 31)
    ))
    
    issue_id = f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}"
    project = draw(st.text(
        alphabet=st.characters(min_codepoint=65, max_codepoint=90),
        min_size=2,
        max_size=10
    ))
    
    issue_type = draw(st.sampled_from(['Story', 'Bug', 'Task', 'Epic', 'Subtask']))
    
    summary = draw(st.text(min_size=5, max_size=100).filter(lambda x: x.strip() != ''))
    description = draw(st.text(min_size=0, max_size=500))
    
    status = draw(st.sampled_from(['To Do', 'In Progress', 'Blocked', 'Done', 'Resolved', 'Closed']))
    
    created_at = base_time
    updated_at = base_time + timedelta(days=draw(st.integers(min_value=0, max_value=30)))
    
    reporter = draw(generate_user())
    assignee = draw(st.one_of(st.none(), generate_user()))
    
    labels = draw(st.lists(
        st.text(
            alphabet=st.characters(min_codepoint=97, max_codepoint=122),
            min_size=2,
            max_size=20
        ),
        max_size=5
    ))
    
    components = draw(st.lists(
        st.text(min_size=2, max_size=20).filter(lambda x: x.strip() != ''),
        max_size=3
    ))
    
    priority = draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical', '']))
    
    resolution = draw(st.one_of(
        st.none(),
        st.sampled_from(['Done', 'Resolved', 'Closed', 'Fixed', 'Won\'t Fix'])
    ))
    
    # Generate changelog entries
    num_changelog = draw(st.integers(min_value=0, max_value=10))
    changelog = [draw(generate_changelog_entry(base_time)) for _ in range(num_changelog)]
    changelog.sort(key=lambda c: c.at)
    
    # Generate comments
    num_comments = draw(st.integers(min_value=0, max_value=5))
    comments = [draw(generate_comment(base_time)) for _ in range(num_comments)]
    comments.sort(key=lambda c: c.created)
    
    # Generate sprint history
    num_sprints = draw(st.integers(min_value=0, max_value=3))
    sprint_history = [draw(generate_sprint_entry(base_time)) for _ in range(num_sprints)]
    
    # Generate fix versions
    num_versions = draw(st.integers(min_value=0, max_value=3))
    fix_versions = [draw(generate_version()) for _ in range(num_versions)]
    
    # Generate issue links
    num_links = draw(st.integers(min_value=0, max_value=5))
    issue_links = [draw(generate_issue_link()) for _ in range(num_links)]
    
    raw_json = {'key': issue_id, 'fields': {}}
    
    return NormalizedIssue(
        issue_id=issue_id,
        project=project,
        type=issue_type,
        summary=summary,
        description=description,
        status=status,
        created_at=created_at,
        updated_at=updated_at,
        reporter=reporter,
        assignee=assignee,
        labels=labels,
        components=components,
        priority=priority,
        resolution=resolution,
        changelog=changelog,
        comments=comments,
        sprint_history=sprint_history,
        fix_versions=fix_versions,
        issue_links=issue_links,
        raw_json=raw_json
    )


@st.composite
def generate_issue_with_status_transitions(draw) -> NormalizedIssue:
    """
    Generate a NormalizedIssue with specific status transitions for cycle time testing.
    
    This generator ensures the issue has status transitions including at least
    one transition to "In Progress" and optionally a transition to a resolved state.
    
    Returns:
        NormalizedIssue with status transitions in changelog
    """
    base_time = draw(st.datetimes(
        min_value=datetime(2020, 1, 1),
        max_value=datetime(2024, 12, 31)
    ))
    
    issue_id = f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}"
    project = draw(st.text(
        alphabet=st.characters(min_codepoint=65, max_codepoint=90),
        min_size=2,
        max_size=10
    ))
    
    reporter = draw(generate_user())
    assignee = draw(st.one_of(st.none(), generate_user()))
    
    # Generate status transitions
    num_transitions = draw(st.integers(min_value=2, max_value=10))
    changelog = []
    
    current_time = base_time
    statuses = ['To Do', 'In Progress', 'Blocked', 'In Progress', 'Done', 'Resolved', 'Closed']
    
    # Ensure we have at least one "In Progress" transition
    has_in_progress = False
    has_resolved = draw(st.booleans())  # Randomly decide if issue is resolved
    
    for i in range(num_transitions):
        hours_offset = draw(st.integers(min_value=1, max_value=48))
        current_time = current_time + timedelta(hours=hours_offset)
        
        if i == 0:
            # First transition: To Do -> In Progress
            from_val = 'To Do'
            to_val = 'In Progress'
            has_in_progress = True
        elif i == num_transitions - 1 and has_resolved:
            # Last transition: -> Done/Resolved/Closed
            from_val = draw(st.sampled_from(['In Progress', 'Blocked']))
            to_val = draw(st.sampled_from(['Done', 'Resolved', 'Closed']))
        else:
            # Random transitions
            from_val = draw(st.sampled_from(statuses))
            to_val = draw(st.sampled_from(statuses))
            if not has_in_progress and i < num_transitions - 1:
                to_val = 'In Progress'
                has_in_progress = True
        
        by_user = assignee.id if assignee else reporter.id
        
        changelog.append(ChangelogEntry(
            at=current_time,
            field='status',
            from_val=from_val,
            to_val=to_val,
            by=by_user
        ))
    
    # Sort changelog by timestamp
    changelog.sort(key=lambda c: c.at)
    
    # Determine final status from last transition
    final_status = changelog[-1].to_val if changelog else 'To Do'
    resolution = draw(st.sampled_from(['Done', 'Resolved', 'Closed'])) if final_status in ['Done', 'Resolved', 'Closed'] else None
    
    updated_at = changelog[-1].at if changelog else base_time
    
    return NormalizedIssue(
        issue_id=issue_id,
        project=project,
        type=draw(st.sampled_from(['Story', 'Bug', 'Task'])),
        summary=draw(st.text(min_size=5, max_size=100).filter(lambda x: x.strip() != '')),
        description=draw(st.text(min_size=0, max_size=200)),
        status=final_status,
        created_at=base_time,
        updated_at=updated_at,
        reporter=reporter,
        assignee=assignee,
        labels=draw(st.lists(st.text(min_size=2, max_size=20), max_size=3)),
        components=draw(st.lists(st.text(min_size=2, max_size=20), max_size=2)),
        priority=draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical'])),
        resolution=resolution,
        changelog=changelog,
        comments=[],
        sprint_history=[],
        fix_versions=[],
        issue_links=[],
        raw_json={'key': issue_id}
    )


@st.composite
def generate_issue_with_blocked_periods(draw) -> NormalizedIssue:
    """
    Generate a NormalizedIssue with blocked periods for blocked time testing.
    
    This generator ensures the issue has at least one period where it was in
    "Blocked" status, with clear entry and exit transitions.
    
    Returns:
        NormalizedIssue with blocked periods in changelog
    """
    base_time = draw(st.datetimes(
        min_value=datetime(2020, 1, 1),
        max_value=datetime(2024, 12, 31)
    ))
    
    issue_id = f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}"
    project = draw(st.text(
        alphabet=st.characters(min_codepoint=65, max_codepoint=90),
        min_size=2,
        max_size=10
    ))
    
    reporter = draw(generate_user())
    assignee = draw(st.one_of(st.none(), generate_user()))
    
    # Generate changelog with blocked periods
    num_blocked_periods = draw(st.integers(min_value=1, max_value=3))
    changelog = []
    
    current_time = base_time
    by_user = assignee.id if assignee else reporter.id
    
    # Start with To Do -> In Progress
    current_time = current_time + timedelta(hours=draw(st.integers(min_value=1, max_value=24)))
    changelog.append(ChangelogEntry(
        at=current_time,
        field='status',
        from_val='To Do',
        to_val='In Progress',
        by=by_user
    ))
    
    # Add blocked periods
    for _ in range(num_blocked_periods):
        # Transition to Blocked
        current_time = current_time + timedelta(hours=draw(st.integers(min_value=1, max_value=48)))
        changelog.append(ChangelogEntry(
            at=current_time,
            field='status',
            from_val='In Progress',
            to_val='Blocked',
            by=by_user
        ))
        
        # Transition out of Blocked
        current_time = current_time + timedelta(hours=draw(st.integers(min_value=1, max_value=72)))
        changelog.append(ChangelogEntry(
            at=current_time,
            field='status',
            from_val='Blocked',
            to_val='In Progress',
            by=by_user
        ))
    
    # Optionally add more transitions
    num_extra = draw(st.integers(min_value=0, max_value=3))
    for _ in range(num_extra):
        current_time = current_time + timedelta(hours=draw(st.integers(min_value=1, max_value=24)))
        from_val = draw(st.sampled_from(['In Progress', 'To Do']))
        to_val = draw(st.sampled_from(['In Progress', 'Done', 'Resolved']))
        changelog.append(ChangelogEntry(
            at=current_time,
            field='status',
            from_val=from_val,
            to_val=to_val,
            by=by_user
        ))
    
    # Sort changelog by timestamp
    changelog.sort(key=lambda c: c.at)
    
    final_status = changelog[-1].to_val if changelog else 'In Progress'
    resolution = draw(st.sampled_from(['Done', 'Resolved'])) if final_status in ['Done', 'Resolved'] else None
    updated_at = changelog[-1].at if changelog else base_time
    
    return NormalizedIssue(
        issue_id=issue_id,
        project=project,
        type=draw(st.sampled_from(['Story', 'Bug', 'Task'])),
        summary=draw(st.text(min_size=5, max_size=100).filter(lambda x: x.strip() != '')),
        description=draw(st.text(min_size=0, max_size=200)),
        status=final_status,
        created_at=base_time,
        updated_at=updated_at,
        reporter=reporter,
        assignee=assignee,
        labels=draw(st.lists(st.text(min_size=2, max_size=20), max_size=3)),
        components=draw(st.lists(st.text(min_size=2, max_size=20), max_size=2)),
        priority=draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical'])),
        resolution=resolution,
        changelog=changelog,
        comments=[],
        sprint_history=[],
        fix_versions=[],
        issue_links=[],
        raw_json={'key': issue_id}
    )


@st.composite
def generate_raw_jira_issue(draw) -> dict:
    """
    Generate a raw JIRA API response for normalization testing.
    
    This generator creates a dictionary matching the structure of JIRA's REST API
    response for an issue, including all fields that the normalizer expects.
    
    Returns:
        Dictionary representing raw JIRA issue JSON
    """
    base_time = draw(st.datetimes(
        min_value=datetime(2020, 1, 1),
        max_value=datetime(2024, 12, 31)
    ))
    
    issue_key = f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}"
    project_key = draw(st.text(
        alphabet=st.characters(min_codepoint=65, max_codepoint=90),
        min_size=2,
        max_size=10
    ))
    
    # Generate user data
    def gen_user_dict():
        user_id = draw(st.text(
            alphabet=st.characters(min_codepoint=97, max_codepoint=122),
            min_size=5,
            max_size=20
        ))
        display_name = draw(st.text(min_size=3, max_size=50).filter(lambda x: x.strip() != ''))
        email = draw(st.one_of(st.none(), st.emails()))
        
        user_dict = {
            'accountId': user_id,
            'displayName': display_name
        }
        if email:
            user_dict['emailAddress'] = email
        return user_dict
    
    reporter = gen_user_dict()
    assignee = draw(st.one_of(st.none(), st.just(gen_user_dict())))
    
    # Generate changelog
    num_changelog = draw(st.integers(min_value=0, max_value=10))
    histories = []
    for i in range(num_changelog):
        history_time = base_time + timedelta(hours=i * draw(st.integers(min_value=1, max_value=24)))
        num_items = draw(st.integers(min_value=1, max_value=3))
        items = []
        for _ in range(num_items):
            field = draw(st.sampled_from(['status', 'assignee', 'priority', 'labels']))
            from_str = draw(st.one_of(st.none(), st.text(min_size=0, max_size=50)))
            to_str = draw(st.one_of(st.none(), st.text(min_size=0, max_size=50)))
            items.append({
                'field': field,
                'fromString': from_str,
                'toString': to_str
            })
        
        histories.append({
            'created': history_time.isoformat() + 'Z',
            'author': gen_user_dict(),
            'items': items
        })
    
    # Generate comments
    num_comments = draw(st.integers(min_value=0, max_value=5))
    comments = []
    for i in range(num_comments):
        comment_time = base_time + timedelta(hours=i * draw(st.integers(min_value=1, max_value=48)))
        comments.append({
            'id': draw(st.text(min_size=5, max_size=20)),
            'author': gen_user_dict(),
            'created': comment_time.isoformat() + 'Z',
            'body': draw(st.text(min_size=10, max_size=500))
        })
    
    # Build the raw issue structure
    raw_issue = {
        'key': issue_key,
        'fields': {
            'project': {'key': project_key},
            'issuetype': {'name': draw(st.sampled_from(['Story', 'Bug', 'Task', 'Epic']))},
            'summary': draw(st.text(min_size=5, max_size=100).filter(lambda x: x.strip() != '')),
            'description': draw(st.text(min_size=0, max_size=500)),
            'status': {'name': draw(st.sampled_from(['To Do', 'In Progress', 'Blocked', 'Done']))},
            'created': base_time.isoformat() + 'Z',
            'updated': (base_time + timedelta(days=draw(st.integers(min_value=0, max_value=30)))).isoformat() + 'Z',
            'reporter': reporter,
            'assignee': assignee,
            'labels': draw(st.lists(st.text(min_size=2, max_size=20), max_size=5)),
            'components': [{'name': name} for name in draw(st.lists(st.text(min_size=2, max_size=20), max_size=3))],
            'priority': {'name': draw(st.sampled_from(['Low', 'Medium', 'High', 'Critical']))},
            'resolution': draw(st.one_of(
                st.none(),
                st.builds(dict, name=st.sampled_from(['Done', 'Resolved', 'Closed']))
            )),
            'fixVersions': [],
            'issuelinks': [],
            'comment': {'comments': comments}
        },
        'changelog': {'histories': histories}
    }
    
    return raw_issue


@st.composite
def generate_jira_issue(draw) -> dict:
    """
    Generate a JIRA issue structure for connector testing.
    
    This is similar to generate_raw_jira_issue but may have slightly different
    structure for testing the connector's fetch operations.
    
    Returns:
        Dictionary representing JIRA issue from API
    """
    return draw(generate_raw_jira_issue())


@st.composite
def generate_issue_with_timestamp(draw) -> dict:
    """
    Generate a simple issue structure with timestamp for checkpoint testing.
    
    Returns:
        Dictionary with issue_id and updated_at timestamp
    """
    issue_id = f"PROJ-{draw(st.integers(min_value=1, max_value=9999))}"
    updated_at = draw(st.datetimes(
        min_value=datetime(2020, 1, 1),
        max_value=datetime(2024, 12, 31)
    ))
    
    return {
        'issue_id': issue_id,
        'updated_at': updated_at
    }
