"""
Tests for test data generators.

This module verifies that the Hypothesis generators produce valid data
that conforms to the expected schemas.
"""

import pytest
from hypothesis import given, settings
from datetime import datetime

from tests.generators import (
    generate_user,
    generate_changelog_entry,
    generate_comment,
    generate_sprint_entry,
    generate_version,
    generate_issue_link,
    generate_normalized_issue,
    generate_issue_with_status_transitions,
    generate_issue_with_blocked_periods,
    generate_raw_jira_issue,
    generate_jira_issue,
    generate_issue_with_timestamp
)
from src.normalizer.models import (
    User,
    ChangelogEntry,
    Comment,
    SprintEntry,
    Version,
    IssueLink,
    NormalizedIssue
)


class TestBasicGenerators:
    """Tests for basic data generators."""
    
    @given(generate_user())
    @settings(max_examples=20)
    def test_generate_user_produces_valid_user(self, user):
        """Test that generate_user produces valid User objects."""
        assert isinstance(user, User)
        assert len(user.id) >= 5
        assert len(user.display_name) >= 3
        assert user.display_name.strip() != ''
    
    @given(generate_changelog_entry())
    @settings(max_examples=20)
    def test_generate_changelog_entry_produces_valid_entry(self, entry):
        """Test that generate_changelog_entry produces valid ChangelogEntry objects."""
        assert isinstance(entry, ChangelogEntry)
        assert isinstance(entry.at, datetime)
        assert entry.field in ['status', 'assignee', 'priority', 'labels', 'resolution', 'Sprint', 'Fix Version', 'description', 'summary']
        assert len(entry.by) >= 5
    
    @given(generate_comment())
    @settings(max_examples=20)
    def test_generate_comment_produces_valid_comment(self, comment):
        """Test that generate_comment produces valid Comment objects."""
        assert isinstance(comment, Comment)
        assert isinstance(comment.created, datetime)
        assert len(comment.id) >= 5
        assert len(comment.author) >= 5
        assert len(comment.body) >= 10
    
    @given(generate_sprint_entry())
    @settings(max_examples=20)
    def test_generate_sprint_entry_produces_valid_entry(self, sprint):
        """Test that generate_sprint_entry produces valid SprintEntry objects."""
        assert isinstance(sprint, SprintEntry)
        assert sprint.sprint_id >= 1
        assert isinstance(sprint.entered_at, datetime)
        if sprint.left_at:
            assert sprint.left_at > sprint.entered_at
    
    @given(generate_version())
    @settings(max_examples=20)
    def test_generate_version_produces_valid_version(self, version):
        """Test that generate_version produces valid Version objects."""
        assert isinstance(version, Version)
        assert len(version.name) >= 1
        assert isinstance(version.released, bool)
    
    @given(generate_issue_link())
    @settings(max_examples=20)
    def test_generate_issue_link_produces_valid_link(self, link):
        """Test that generate_issue_link produces valid IssueLink objects."""
        assert isinstance(link, IssueLink)
        assert link.type in ['blocks', 'is blocked by', 'relates to', 'duplicates', 'is duplicated by']
        assert link.issue_key.startswith('PROJ-')


class TestComplexGenerators:
    """Tests for complex data generators."""
    
    @given(generate_normalized_issue())
    @settings(max_examples=20)
    def test_generate_normalized_issue_produces_valid_issue(self, issue):
        """Test that generate_normalized_issue produces valid NormalizedIssue objects."""
        assert isinstance(issue, NormalizedIssue)
        assert issue.issue_id.startswith('PROJ-')
        assert len(issue.project) >= 2
        assert issue.type in ['Story', 'Bug', 'Task', 'Epic', 'Subtask']
        assert len(issue.summary) >= 5
        assert issue.summary.strip() != ''
        assert issue.status in ['To Do', 'In Progress', 'Blocked', 'Done', 'Resolved', 'Closed']
        assert isinstance(issue.created_at, datetime)
        assert isinstance(issue.updated_at, datetime)
        assert issue.updated_at >= issue.created_at
        assert isinstance(issue.reporter, User)
        
        # Verify changelog is sorted
        if len(issue.changelog) > 1:
            for i in range(len(issue.changelog) - 1):
                assert issue.changelog[i].at <= issue.changelog[i + 1].at
        
        # Verify comments are sorted
        if len(issue.comments) > 1:
            for i in range(len(issue.comments) - 1):
                assert issue.comments[i].created <= issue.comments[i + 1].created
    
    @given(generate_issue_with_status_transitions())
    @settings(max_examples=20)
    def test_generate_issue_with_status_transitions_has_transitions(self, issue):
        """Test that generated issue has status transitions."""
        assert isinstance(issue, NormalizedIssue)
        assert len(issue.changelog) >= 2
        
        # Verify all changelog entries are status changes
        for entry in issue.changelog:
            assert entry.field == 'status'
        
        # Verify at least one "In Progress" transition exists
        has_in_progress = any(entry.to_val == 'In Progress' for entry in issue.changelog)
        assert has_in_progress, "Issue should have at least one transition to 'In Progress'"
        
        # Verify changelog is sorted by time
        for i in range(len(issue.changelog) - 1):
            assert issue.changelog[i].at <= issue.changelog[i + 1].at
    
    @given(generate_issue_with_blocked_periods())
    @settings(max_examples=20)
    def test_generate_issue_with_blocked_periods_has_blocked_status(self, issue):
        """Test that generated issue has blocked periods."""
        assert isinstance(issue, NormalizedIssue)
        assert len(issue.changelog) >= 2
        
        # Verify at least one "Blocked" status exists
        has_blocked = any(entry.to_val == 'Blocked' for entry in issue.changelog)
        assert has_blocked, "Issue should have at least one transition to 'Blocked'"
        
        # Verify there's a transition out of Blocked
        blocked_indices = [i for i, entry in enumerate(issue.changelog) if entry.to_val == 'Blocked']
        for idx in blocked_indices:
            if idx + 1 < len(issue.changelog):
                # There should be a transition out of blocked
                assert issue.changelog[idx + 1].from_val == 'Blocked'
        
        # Verify changelog is sorted by time
        for i in range(len(issue.changelog) - 1):
            assert issue.changelog[i].at <= issue.changelog[i + 1].at
    
    @given(generate_raw_jira_issue())
    @settings(max_examples=20)
    def test_generate_raw_jira_issue_has_required_structure(self, raw_issue):
        """Test that generated raw JIRA issue has required structure."""
        assert isinstance(raw_issue, dict)
        assert 'key' in raw_issue
        assert raw_issue['key'].startswith('PROJ-')
        assert 'fields' in raw_issue
        
        fields = raw_issue['fields']
        assert 'project' in fields
        assert 'issuetype' in fields
        assert 'summary' in fields
        assert 'status' in fields
        assert 'created' in fields
        assert 'updated' in fields
        assert 'reporter' in fields
        
        # Verify reporter structure
        assert 'accountId' in fields['reporter']
        assert 'displayName' in fields['reporter']
        
        # Verify changelog structure
        assert 'changelog' in raw_issue
        assert 'histories' in raw_issue['changelog']
        
        # Verify comment structure
        assert 'comment' in fields
        assert 'comments' in fields['comment']
    
    @given(generate_jira_issue())
    @settings(max_examples=20)
    def test_generate_jira_issue_produces_valid_structure(self, jira_issue):
        """Test that generate_jira_issue produces valid structure."""
        assert isinstance(jira_issue, dict)
        assert 'key' in jira_issue
        assert 'fields' in jira_issue
    
    @given(generate_issue_with_timestamp())
    @settings(max_examples=20)
    def test_generate_issue_with_timestamp_has_required_fields(self, issue):
        """Test that generated issue has issue_id and updated_at."""
        assert isinstance(issue, dict)
        assert 'issue_id' in issue
        assert 'updated_at' in issue
        assert issue['issue_id'].startswith('PROJ-')
        assert isinstance(issue['updated_at'], datetime)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
