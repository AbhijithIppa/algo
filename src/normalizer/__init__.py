"""Normalization Layer - Transforms raw JIRA data into consistent schema."""

from .models import (
    User,
    ChangelogEntry,
    Comment,
    SprintEntry,
    Version,
    IssueLink,
    NormalizedIssue
)

from .normalizer import (
    normalize_issue,
    extract_changelog,
    extract_comments,
    extract_sprint_history,
    extract_issue_links,
    parse_timestamp,
    extract_user
)

__all__ = [
    # Models
    'User',
    'ChangelogEntry',
    'Comment',
    'SprintEntry',
    'Version',
    'IssueLink',
    'NormalizedIssue',
    # Functions
    'normalize_issue',
    'extract_changelog',
    'extract_comments',
    'extract_sprint_history',
    'extract_issue_links',
    'parse_timestamp',
    'extract_user',
]
