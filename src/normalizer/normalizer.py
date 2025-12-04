"""
Normalization functions for transforming raw JIRA data.

This module provides functions to transform raw JIRA API responses into
the normalized schema defined in models.py.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from .models import (
    NormalizedIssue,
    User,
    ChangelogEntry,
    Comment,
    SprintEntry,
    Version,
    IssueLink
)

logger = logging.getLogger(__name__)


def extract_text_from_adf(adf_content: Any) -> str:
    """
    Extract plain text from Atlassian Document Format (ADF).
    
    Args:
        adf_content: ADF content (can be string or dict)
        
    Returns:
        Plain text string
    """
    if not adf_content:
        return ''
    
    # If already a string, return it
    if isinstance(adf_content, str):
        return adf_content
    
    # If it's a dict (ADF format), extract text
    if isinstance(adf_content, dict):
        text_parts = []
        
        def extract_text(node):
            if isinstance(node, dict):
                # If node has text, add it
                if 'text' in node:
                    text_parts.append(node['text'])
                
                # Recursively process content
                if 'content' in node and isinstance(node['content'], list):
                    for child in node['content']:
                        extract_text(child)
            elif isinstance(node, list):
                for item in node:
                    extract_text(item)
        
        extract_text(adf_content)
        return ' '.join(text_parts)
    
    return str(adf_content)


def parse_timestamp(timestamp_str: Optional[str]) -> Optional[datetime]:
    """
    Parse a JIRA timestamp string into a datetime object.
    
    Args:
        timestamp_str: ISO format timestamp string
        
    Returns:
        datetime object or None if parsing fails
    """
    if not timestamp_str:
        return None
    
    try:
        # JIRA typically returns ISO 8601 format with timezone
        # Handle both with and without microseconds
        if '.' in timestamp_str:
            # Has microseconds
            return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
        else:
            # No microseconds
            return datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
    except (ValueError, AttributeError) as e:
        logger.warning(f"Failed to parse timestamp '{timestamp_str}': {e}")
        return None


def extract_user(user_data: Optional[Dict[str, Any]]) -> Optional[User]:
    """
    Extract user information from JIRA user object.
    
    Args:
        user_data: Raw JIRA user object
        
    Returns:
        User object or None if data is missing
    """
    if not user_data:
        return None
    
    try:
        return User(
            id=user_data.get('accountId', user_data.get('name', '')),
            display_name=user_data.get('displayName', user_data.get('name', 'Unknown')),
            email=user_data.get('emailAddress')
        )
    except Exception as e:
        logger.warning(f"Failed to extract user from {user_data}: {e}")
        return None


def extract_changelog(raw_changelog: Optional[Dict[str, Any]]) -> List[ChangelogEntry]:
    """
    Extract changelog entries from raw JIRA changelog data.
    
    Args:
        raw_changelog: Raw JIRA changelog object with 'histories' array
        
    Returns:
        List of ChangelogEntry objects
    """
    if not raw_changelog or 'histories' not in raw_changelog:
        return []
    
    entries = []
    
    try:
        for history in raw_changelog.get('histories', []):
            timestamp_str = history.get('created')
            timestamp = parse_timestamp(timestamp_str)
            
            if not timestamp:
                logger.warning(f"Skipping changelog entry with invalid timestamp: {timestamp_str}")
                continue
            
            author = history.get('author', {})
            author_id = author.get('accountId', author.get('name', 'unknown'))
            
            # Each history can have multiple items (field changes)
            for item in history.get('items', []):
                try:
                    entry = ChangelogEntry(
                        at=timestamp,
                        field=item.get('field', ''),
                        from_val=item.get('fromString'),
                        to_val=item.get('toString'),
                        by=author_id
                    )
                    entries.append(entry)
                except Exception as e:
                    logger.warning(f"Failed to create changelog entry: {e}")
                    continue
    
    except Exception as e:
        logger.error(f"Error extracting changelog: {e}")
    
    return entries


def extract_comments(raw_comments: Optional[Dict[str, Any]]) -> List[Comment]:
    """
    Extract comments from raw JIRA comment data.
    
    Args:
        raw_comments: Raw JIRA comment object with 'comments' array
        
    Returns:
        List of Comment objects
    """
    if not raw_comments or 'comments' not in raw_comments:
        return []
    
    comments = []
    
    try:
        for comment_data in raw_comments.get('comments', []):
            try:
                comment_id = comment_data.get('id', '')
                if not comment_id:
                    logger.warning("Skipping comment with missing ID")
                    continue
                
                author = comment_data.get('author', {})
                author_id = author.get('accountId', author.get('name', 'unknown'))
                
                created_str = comment_data.get('created')
                created = parse_timestamp(created_str)
                
                if not created:
                    logger.warning(f"Skipping comment {comment_id} with invalid timestamp")
                    continue
                
                body = extract_text_from_adf(comment_data.get('body', ''))
                
                comment = Comment(
                    id=comment_id,
                    author=author_id,
                    created=created,
                    body=body
                )
                comments.append(comment)
            
            except Exception as e:
                logger.warning(f"Failed to create comment: {e}")
                continue
    
    except Exception as e:
        logger.error(f"Error extracting comments: {e}")
    
    return comments


def extract_sprint_history(raw_changelog: Optional[Dict[str, Any]]) -> List[SprintEntry]:
    """
    Extract sprint history from changelog data.
    
    Sprint changes are tracked in the changelog with field='Sprint'.
    The toString/fromString values contain sprint IDs and names.
    
    Args:
        raw_changelog: Raw JIRA changelog object
        
    Returns:
        List of SprintEntry objects
    """
    if not raw_changelog or 'histories' not in raw_changelog:
        return []
    
    sprint_entries = []
    sprint_tracking: Dict[int, SprintEntry] = {}
    
    try:
        for history in raw_changelog.get('histories', []):
            timestamp_str = history.get('created')
            timestamp = parse_timestamp(timestamp_str)
            
            if not timestamp:
                continue
            
            for item in history.get('items', []):
                field = item.get('field', '').lower()
                
                # Sprint changes can be in 'Sprint' or 'sprint' field
                if field != 'sprint':
                    continue
                
                # Parse sprint IDs from the string values
                # Format is typically: "com.atlassian.greenhopper.service.sprint.Sprint@abc123[id=123,name=Sprint 1]"
                to_val = item.get('toString', '')
                from_val = item.get('fromString', '')
                
                # Extract sprint IDs that were added
                added_sprints = _extract_sprint_ids(to_val)
                removed_sprints = _extract_sprint_ids(from_val)
                
                # Track sprints that were added
                for sprint_id in added_sprints:
                    if sprint_id not in removed_sprints:
                        if sprint_id not in sprint_tracking:
                            sprint_tracking[sprint_id] = SprintEntry(
                                sprint_id=sprint_id,
                                entered_at=timestamp,
                                left_at=None
                            )
                
                # Track sprints that were removed
                for sprint_id in removed_sprints:
                    if sprint_id not in added_sprints:
                        if sprint_id in sprint_tracking and sprint_tracking[sprint_id].left_at is None:
                            sprint_tracking[sprint_id].left_at = timestamp
    
    except Exception as e:
        logger.error(f"Error extracting sprint history: {e}")
    
    return list(sprint_tracking.values())


def _extract_sprint_ids(sprint_string: Optional[str]) -> List[int]:
    """
    Extract sprint IDs from JIRA sprint string format.
    
    Args:
        sprint_string: String containing sprint information
        
    Returns:
        List of sprint IDs
    """
    if not sprint_string:
        return []
    
    sprint_ids = []
    
    try:
        # Split by comma to handle multiple sprints
        parts = sprint_string.split(',')
        
        for part in parts:
            # Look for id=XXX pattern
            if 'id=' in part:
                id_start = part.index('id=') + 3
                id_end = id_start
                
                # Extract digits
                while id_end < len(part) and (part[id_end].isdigit() or part[id_end] == '-'):
                    id_end += 1
                
                if id_end > id_start:
                    sprint_id_str = part[id_start:id_end]
                    try:
                        sprint_id = int(sprint_id_str)
                        sprint_ids.append(sprint_id)
                    except ValueError:
                        pass
    
    except Exception as e:
        logger.warning(f"Failed to extract sprint IDs from '{sprint_string}': {e}")
    
    return sprint_ids


def extract_issue_links(raw_issue_links: Optional[List[Dict[str, Any]]]) -> List[IssueLink]:
    """
    Extract issue links from raw JIRA issue link data.
    
    Args:
        raw_issue_links: List of raw JIRA issue link objects
        
    Returns:
        List of IssueLink objects
    """
    if not raw_issue_links:
        return []
    
    links = []
    
    try:
        for link_data in raw_issue_links:
            try:
                link_type = link_data.get('type', {}).get('name', 'relates_to')
                
                # Determine the related issue key and relationship direction
                if 'outwardIssue' in link_data:
                    issue_key = link_data['outwardIssue'].get('key', '')
                    # Use outward description if available
                    outward_desc = link_data.get('type', {}).get('outward', link_type)
                    link_type = outward_desc
                elif 'inwardIssue' in link_data:
                    issue_key = link_data['inwardIssue'].get('key', '')
                    # Use inward description if available
                    inward_desc = link_data.get('type', {}).get('inward', link_type)
                    link_type = inward_desc
                else:
                    logger.warning(f"Issue link missing both inward and outward issue: {link_data}")
                    continue
                
                if issue_key:
                    link = IssueLink(
                        type=link_type,
                        issue_key=issue_key
                    )
                    links.append(link)
            
            except Exception as e:
                logger.warning(f"Failed to create issue link: {e}")
                continue
    
    except Exception as e:
        logger.error(f"Error extracting issue links: {e}")
    
    return links


def normalize_issue(raw_jira_issue: Dict[str, Any]) -> NormalizedIssue:
    """
    Transform a raw JIRA issue into a normalized issue object.
    
    Args:
        raw_jira_issue: Raw JIRA API response for an issue
        
    Returns:
        NormalizedIssue object
        
    Raises:
        ValueError: If required fields are missing
    """
    try:
        # Extract issue key
        issue_id = raw_jira_issue.get('key')
        if not issue_id:
            raise ValueError("Issue key is required")
        
        # Extract fields object
        fields = raw_jira_issue.get('fields', {})
        
        # Extract required fields
        project_data = fields.get('project', {})
        project = project_data.get('key', '')
        
        issue_type_data = fields.get('issuetype', {})
        issue_type = issue_type_data.get('name', 'Unknown')
        
        summary = fields.get('summary', '')
        description = extract_text_from_adf(fields.get('description', ''))
        
        status_data = fields.get('status', {})
        status = status_data.get('name', 'Unknown')
        
        # Parse timestamps
        created_str = fields.get('created')
        created_at = parse_timestamp(created_str)
        if not created_at:
            logger.warning(f"Issue {issue_id} has invalid created timestamp, using current time")
            created_at = datetime.now(timezone.utc)
        
        updated_str = fields.get('updated')
        updated_at = parse_timestamp(updated_str)
        if not updated_at:
            logger.warning(f"Issue {issue_id} has invalid updated timestamp, using created time")
            updated_at = created_at
        
        # Extract users
        reporter = extract_user(fields.get('reporter'))
        if not reporter:
            # Create a default reporter if missing
            logger.warning(f"Issue {issue_id} missing reporter, using default")
            reporter = User(id='unknown', display_name='Unknown')
        
        assignee = extract_user(fields.get('assignee'))
        
        # Extract labels and components
        labels = fields.get('labels', [])
        components_data = fields.get('components', [])
        components = [comp.get('name', '') for comp in components_data if comp.get('name')]
        
        # Extract priority
        priority_data = fields.get('priority', {})
        priority = priority_data.get('name', '')
        
        # Extract resolution
        resolution_data = fields.get('resolution')
        resolution = resolution_data.get('name') if resolution_data else None
        
        # Extract fix versions
        fix_versions_data = fields.get('fixVersions', [])
        fix_versions = []
        for version_data in fix_versions_data:
            try:
                version = Version(
                    name=version_data.get('name', ''),
                    released=version_data.get('released', False),
                    release_date=version_data.get('releaseDate')
                )
                fix_versions.append(version)
            except Exception as e:
                logger.warning(f"Failed to parse fix version: {e}")
        
        # Extract changelog
        changelog_data = raw_jira_issue.get('changelog')
        changelog = extract_changelog(changelog_data)
        
        # Extract comments
        comment_data = fields.get('comment')
        comments = extract_comments(comment_data)
        
        # Extract sprint history from changelog
        sprint_history = extract_sprint_history(changelog_data)
        
        # Extract issue links
        issue_links_data = fields.get('issuelinks', [])
        issue_links = extract_issue_links(issue_links_data)
        
        # Create normalized issue
        normalized = NormalizedIssue(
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
            raw_json=raw_jira_issue
        )
        
        return normalized
    
    except Exception as e:
        logger.error(f"Failed to normalize issue: {e}")
        raise
