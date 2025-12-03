"""
Example property-based tests using the generators.

This module demonstrates how to use the test data generators
for property-based testing of various components.
"""

import pytest
from hypothesis import given, settings
from datetime import datetime

from tests.generators import (
    generate_normalized_issue,
    generate_issue_with_status_transitions,
    generate_issue_with_blocked_periods,
    generate_raw_jira_issue
)
from src.normalizer import normalize_issue


class TestGeneratorExamples:
    """Example tests demonstrating generator usage."""
    
    # **Feature: jira-analytics-poc, Property 8: Normalization field completeness**
    @given(generate_raw_jira_issue())
    @settings(max_examples=100)
    def test_normalization_preserves_key_fields(self, raw_issue):
        """
        Example: Test that normalization preserves key fields from raw JIRA data.
        
        This demonstrates using generate_raw_jira_issue() for normalization testing.
        """
        normalized = normalize_issue(raw_issue)
        
        # Verify key fields are preserved
        assert normalized.issue_id == raw_issue['key']
        assert normalized.project == raw_issue['fields']['project']['key']
        assert normalized.type == raw_issue['fields']['issuetype']['name']
        assert normalized.summary == raw_issue['fields']['summary']
        assert normalized.status == raw_issue['fields']['status']['name']
    
    @given(generate_normalized_issue())
    @settings(max_examples=100)
    def test_issue_timestamps_are_valid(self, issue):
        """
        Example: Test that issue timestamps follow logical constraints.
        
        This demonstrates using generate_normalized_issue() for general testing.
        """
        # updated_at should always be >= created_at
        assert issue.updated_at >= issue.created_at
        
        # All changelog entries should be after creation
        for entry in issue.changelog:
            assert entry.at >= issue.created_at
        
        # All comments should be after creation
        for comment in issue.comments:
            assert comment.created >= issue.created_at
    
    @given(generate_issue_with_status_transitions())
    @settings(max_examples=100)
    def test_status_transitions_are_chronological(self, issue):
        """
        Example: Test that status transitions are in chronological order.
        
        This demonstrates using generate_issue_with_status_transitions()
        for cycle time testing.
        """
        # Verify all changelog entries are status changes
        for entry in issue.changelog:
            assert entry.field == 'status'
        
        # Verify chronological order
        if len(issue.changelog) > 1:
            for i in range(len(issue.changelog) - 1):
                assert issue.changelog[i].at <= issue.changelog[i + 1].at
        
        # Verify at least one "In Progress" transition exists
        has_in_progress = any(
            entry.to_val == 'In Progress' 
            for entry in issue.changelog
        )
        assert has_in_progress
    
    @given(generate_issue_with_blocked_periods())
    @settings(max_examples=100)
    def test_blocked_periods_have_entry_and_exit(self, issue):
        """
        Example: Test that blocked periods have both entry and exit transitions.
        
        This demonstrates using generate_issue_with_blocked_periods()
        for blocked time testing.
        """
        # Find all transitions to "Blocked"
        blocked_entries = [
            i for i, entry in enumerate(issue.changelog)
            if entry.to_val == 'Blocked'
        ]
        
        # Verify at least one blocked period exists
        assert len(blocked_entries) > 0
        
        # For each blocked entry, verify there's an exit
        # (except possibly the last entry if still blocked)
        for idx in blocked_entries:
            if idx + 1 < len(issue.changelog):
                # There should be a transition out of blocked
                next_entry = issue.changelog[idx + 1]
                assert next_entry.from_val == 'Blocked'
    
    @given(generate_normalized_issue())
    @settings(max_examples=100)
    def test_issue_collections_are_valid(self, issue):
        """
        Example: Test that issue collections (labels, components, etc.) are valid.
        
        This demonstrates testing collection fields.
        """
        # Labels should be a list
        assert isinstance(issue.labels, list)
        
        # Components should be a list
        assert isinstance(issue.components, list)
        
        # Changelog should be a list
        assert isinstance(issue.changelog, list)
        
        # Comments should be a list
        assert isinstance(issue.comments, list)
        
        # Sprint history should be a list
        assert isinstance(issue.sprint_history, list)
        
        # All collections should have reasonable sizes
        assert len(issue.labels) <= 5
        assert len(issue.components) <= 3
        assert len(issue.changelog) <= 10
        assert len(issue.comments) <= 5
        assert len(issue.sprint_history) <= 3


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
