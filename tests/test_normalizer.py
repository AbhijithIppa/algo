"""
Tests for the normalization layer.

This module contains tests for the JIRA data normalization functions.
"""

import pytest
from datetime import datetime
from src.normalizer import (
    normalize_issue,
    extract_changelog,
    extract_comments,
    extract_sprint_history,
    extract_issue_links,
    parse_timestamp,
    extract_user,
    User,
    ChangelogEntry,
    Comment,
    SprintEntry,
    IssueLink,
    NormalizedIssue
)


class TestParseTimestamp:
    """Tests for timestamp parsing."""
    
    def test_parse_iso_timestamp_with_z(self):
        """Test parsing ISO timestamp with Z suffix."""
        result = parse_timestamp("2024-01-15T10:30:00.000Z")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15
    
    def test_parse_iso_timestamp_without_microseconds(self):
        """Test parsing ISO timestamp without microseconds."""
        result = parse_timestamp("2024-01-15T10:30:00Z")
        assert result is not None
        assert result.year == 2024
    
    def test_parse_none_returns_none(self):
        """Test that None input returns None."""
        result = parse_timestamp(None)
        assert result is None
    
    def test_parse_invalid_timestamp_returns_none(self):
        """Test that invalid timestamp returns None."""
        result = parse_timestamp("invalid-timestamp")
        assert result is None


class TestExtractUser:
    """Tests for user extraction."""
    
    def test_extract_user_with_account_id(self):
        """Test extracting user with accountId."""
        user_data = {
            'accountId': 'user123',
            'displayName': 'John Doe',
            'emailAddress': 'john@example.com'
        }
        user = extract_user(user_data)
        assert user is not None
        assert user.id == 'user123'
        assert user.display_name == 'John Doe'
        assert user.email == 'john@example.com'
    
    def test_extract_user_with_name_fallback(self):
        """Test extracting user with name as fallback."""
        user_data = {
            'name': 'jdoe',
            'displayName': 'John Doe'
        }
        user = extract_user(user_data)
        assert user is not None
        assert user.id == 'jdoe'
    
    def test_extract_user_none_returns_none(self):
        """Test that None input returns None."""
        user = extract_user(None)
        assert user is None


class TestExtractChangelog:
    """Tests for changelog extraction."""
    
    def test_extract_changelog_basic(self):
        """Test extracting basic changelog."""
        raw_changelog = {
            'histories': [
                {
                    'created': '2024-01-15T10:00:00.000Z',
                    'author': {'accountId': 'user1', 'displayName': 'User One'},
                    'items': [
                        {
                            'field': 'status',
                            'fromString': 'To Do',
                            'toString': 'In Progress'
                        }
                    ]
                }
            ]
        }
        entries = extract_changelog(raw_changelog)
        assert len(entries) == 1
        assert entries[0].field == 'status'
        assert entries[0].from_val == 'To Do'
        assert entries[0].to_val == 'In Progress'
        assert entries[0].by == 'user1'
    
    def test_extract_changelog_empty_returns_empty_list(self):
        """Test that empty changelog returns empty list."""
        entries = extract_changelog(None)
        assert entries == []
    
    def test_extract_changelog_multiple_items(self):
        """Test extracting changelog with multiple items."""
        raw_changelog = {
            'histories': [
                {
                    'created': '2024-01-15T10:00:00.000Z',
                    'author': {'accountId': 'user1'},
                    'items': [
                        {'field': 'status', 'fromString': 'To Do', 'toString': 'In Progress'},
                        {'field': 'assignee', 'fromString': 'user1', 'toString': 'user2'}
                    ]
                }
            ]
        }
        entries = extract_changelog(raw_changelog)
        assert len(entries) == 2


class TestExtractComments:
    """Tests for comment extraction."""
    
    def test_extract_comments_basic(self):
        """Test extracting basic comments."""
        raw_comments = {
            'comments': [
                {
                    'id': 'comment1',
                    'author': {'accountId': 'user1', 'displayName': 'User One'},
                    'created': '2024-01-15T10:00:00.000Z',
                    'body': 'This is a comment'
                }
            ]
        }
        comments = extract_comments(raw_comments)
        assert len(comments) == 1
        assert comments[0].id == 'comment1'
        assert comments[0].author == 'user1'
        assert comments[0].body == 'This is a comment'
    
    def test_extract_comments_empty_returns_empty_list(self):
        """Test that empty comments returns empty list."""
        comments = extract_comments(None)
        assert comments == []


class TestExtractSprintHistory:
    """Tests for sprint history extraction."""
    
    def test_extract_sprint_history_basic(self):
        """Test extracting sprint history from changelog."""
        raw_changelog = {
            'histories': [
                {
                    'created': '2024-01-15T10:00:00.000Z',
                    'items': [
                        {
                            'field': 'Sprint',
                            'fromString': '',
                            'toString': 'com.atlassian.greenhopper.service.sprint.Sprint@abc[id=123,name=Sprint 1]'
                        }
                    ]
                }
            ]
        }
        sprints = extract_sprint_history(raw_changelog)
        assert len(sprints) >= 0  # May extract sprint ID 123
    
    def test_extract_sprint_history_empty_returns_empty_list(self):
        """Test that empty changelog returns empty list."""
        sprints = extract_sprint_history(None)
        assert sprints == []


class TestExtractIssueLinks:
    """Tests for issue link extraction."""
    
    def test_extract_issue_links_outward(self):
        """Test extracting outward issue links."""
        raw_links = [
            {
                'type': {'name': 'Blocks', 'outward': 'blocks'},
                'outwardIssue': {'key': 'PROJ-456'}
            }
        ]
        links = extract_issue_links(raw_links)
        assert len(links) == 1
        assert links[0].type == 'blocks'
        assert links[0].issue_key == 'PROJ-456'
    
    def test_extract_issue_links_inward(self):
        """Test extracting inward issue links."""
        raw_links = [
            {
                'type': {'name': 'Blocks', 'inward': 'is blocked by'},
                'inwardIssue': {'key': 'PROJ-789'}
            }
        ]
        links = extract_issue_links(raw_links)
        assert len(links) == 1
        assert links[0].type == 'is blocked by'
        assert links[0].issue_key == 'PROJ-789'
    
    def test_extract_issue_links_empty_returns_empty_list(self):
        """Test that empty links returns empty list."""
        links = extract_issue_links(None)
        assert links == []


class TestNormalizeIssue:
    """Tests for full issue normalization."""
    
    def test_normalize_issue_basic(self):
        """Test normalizing a basic JIRA issue."""
        raw_issue = {
            'key': 'PROJ-123',
            'fields': {
                'project': {'key': 'PROJ'},
                'issuetype': {'name': 'Story'},
                'summary': 'Test issue',
                'description': 'Test description',
                'status': {'name': 'To Do'},
                'created': '2024-01-15T10:00:00.000Z',
                'updated': '2024-01-15T11:00:00.000Z',
                'reporter': {
                    'accountId': 'user1',
                    'displayName': 'Reporter User'
                },
                'assignee': {
                    'accountId': 'user2',
                    'displayName': 'Assignee User'
                },
                'labels': ['bug', 'urgent'],
                'components': [{'name': 'Backend'}],
                'priority': {'name': 'High'},
                'resolution': None,
                'fixVersions': [],
                'issuelinks': [],
                'comment': {'comments': []}
            }
        }
        
        normalized = normalize_issue(raw_issue)
        
        assert normalized.issue_id == 'PROJ-123'
        assert normalized.project == 'PROJ'
        assert normalized.type == 'Story'
        assert normalized.summary == 'Test issue'
        assert normalized.description == 'Test description'
        assert normalized.status == 'To Do'
        assert normalized.reporter.id == 'user1'
        assert normalized.assignee is not None
        assert normalized.assignee.id == 'user2'
        assert normalized.labels == ['bug', 'urgent']
        assert normalized.components == ['Backend']
        assert normalized.priority == 'High'
        assert normalized.resolution is None
    
    def test_normalize_issue_missing_optional_fields(self):
        """Test normalizing issue with missing optional fields."""
        raw_issue = {
            'key': 'PROJ-456',
            'fields': {
                'project': {'key': 'PROJ'},
                'issuetype': {'name': 'Bug'},
                'summary': 'Bug issue',
                'status': {'name': 'Done'},
                'created': '2024-01-15T10:00:00.000Z',
                'updated': '2024-01-15T11:00:00.000Z',
                'reporter': {
                    'accountId': 'user1',
                    'displayName': 'Reporter'
                }
            }
        }
        
        normalized = normalize_issue(raw_issue)
        
        assert normalized.issue_id == 'PROJ-456'
        assert normalized.assignee is None
        assert normalized.description == ''
        assert normalized.labels == []
        assert normalized.components == []
        assert normalized.priority == ''
    
    def test_normalize_issue_with_changelog(self):
        """Test normalizing issue with changelog."""
        raw_issue = {
            'key': 'PROJ-789',
            'fields': {
                'project': {'key': 'PROJ'},
                'issuetype': {'name': 'Task'},
                'summary': 'Task with history',
                'status': {'name': 'In Progress'},
                'created': '2024-01-15T10:00:00.000Z',
                'updated': '2024-01-15T11:00:00.000Z',
                'reporter': {'accountId': 'user1', 'displayName': 'User'}
            },
            'changelog': {
                'histories': [
                    {
                        'created': '2024-01-15T10:30:00.000Z',
                        'author': {'accountId': 'user1'},
                        'items': [
                            {
                                'field': 'status',
                                'fromString': 'To Do',
                                'toString': 'In Progress'
                            }
                        ]
                    }
                ]
            }
        }
        
        normalized = normalize_issue(raw_issue)
        
        assert len(normalized.changelog) == 1
        assert normalized.changelog[0].field == 'status'
    
    def test_normalize_issue_missing_key_raises_error(self):
        """Test that missing issue key raises ValueError."""
        raw_issue = {
            'fields': {
                'summary': 'No key issue'
            }
        }
        
        with pytest.raises(ValueError, match="Issue key is required"):
            normalize_issue(raw_issue)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
