"""
Demo script for the normalization layer.

This script demonstrates how to use the normalization layer to transform
raw JIRA API responses into normalized issue objects.
"""

import json
from src.normalizer import normalize_issue


def main():
    """Demonstrate normalization of a sample JIRA issue."""
    
    # Sample raw JIRA issue (simplified version of actual API response)
    raw_jira_issue = {
        'key': 'DEMO-123',
        'fields': {
            'project': {'key': 'DEMO', 'name': 'Demo Project'},
            'issuetype': {'name': 'Story'},
            'summary': 'Implement user authentication',
            'description': 'Add OAuth 2.0 authentication to the application',
            'status': {'name': 'In Progress'},
            'created': '2024-01-15T10:00:00.000Z',
            'updated': '2024-01-20T14:30:00.000Z',
            'reporter': {
                'accountId': 'user123',
                'displayName': 'John Doe',
                'emailAddress': 'john.doe@example.com'
            },
            'assignee': {
                'accountId': 'user456',
                'displayName': 'Jane Smith',
                'emailAddress': 'jane.smith@example.com'
            },
            'labels': ['security', 'authentication', 'high-priority'],
            'components': [
                {'name': 'Backend'},
                {'name': 'Security'}
            ],
            'priority': {'name': 'High'},
            'resolution': None,
            'fixVersions': [
                {
                    'name': 'v2.0.0',
                    'released': False,
                    'releaseDate': '2024-03-01'
                }
            ],
            'issuelinks': [
                {
                    'type': {
                        'name': 'Blocks',
                        'outward': 'blocks',
                        'inward': 'is blocked by'
                    },
                    'outwardIssue': {'key': 'DEMO-124'}
                }
            ],
            'comment': {
                'comments': [
                    {
                        'id': 'comment1',
                        'author': {
                            'accountId': 'user123',
                            'displayName': 'John Doe'
                        },
                        'created': '2024-01-16T09:00:00.000Z',
                        'body': 'Started working on OAuth integration'
                    },
                    {
                        'id': 'comment2',
                        'author': {
                            'accountId': 'user456',
                            'displayName': 'Jane Smith'
                        },
                        'created': '2024-01-18T11:30:00.000Z',
                        'body': 'Reviewed the implementation, looks good!'
                    }
                ]
            }
        },
        'changelog': {
            'histories': [
                {
                    'created': '2024-01-15T10:30:00.000Z',
                    'author': {
                        'accountId': 'user123',
                        'displayName': 'John Doe'
                    },
                    'items': [
                        {
                            'field': 'status',
                            'fromString': 'To Do',
                            'toString': 'In Progress'
                        }
                    ]
                },
                {
                    'created': '2024-01-16T14:00:00.000Z',
                    'author': {
                        'accountId': 'user123',
                        'displayName': 'John Doe'
                    },
                    'items': [
                        {
                            'field': 'assignee',
                            'fromString': None,
                            'toString': 'Jane Smith'
                        }
                    ]
                }
            ]
        }
    }
    
    print("=" * 80)
    print("JIRA Normalization Layer Demo")
    print("=" * 80)
    print()
    
    # Normalize the issue
    print("Normalizing raw JIRA issue...")
    normalized_issue = normalize_issue(raw_jira_issue)
    
    print(f"\n✓ Successfully normalized issue: {normalized_issue.issue_id}")
    print()
    
    # Display normalized data
    print("-" * 80)
    print("NORMALIZED ISSUE DATA")
    print("-" * 80)
    print(f"Issue ID:     {normalized_issue.issue_id}")
    print(f"Project:      {normalized_issue.project}")
    print(f"Type:         {normalized_issue.type}")
    print(f"Summary:      {normalized_issue.summary}")
    print(f"Status:       {normalized_issue.status}")
    print(f"Priority:     {normalized_issue.priority}")
    print(f"Reporter:     {normalized_issue.reporter.display_name} ({normalized_issue.reporter.id})")
    
    if normalized_issue.assignee:
        print(f"Assignee:     {normalized_issue.assignee.display_name} ({normalized_issue.assignee.id})")
    
    print(f"Labels:       {', '.join(normalized_issue.labels)}")
    print(f"Components:   {', '.join(normalized_issue.components)}")
    print(f"Created:      {normalized_issue.created_at}")
    print(f"Updated:      {normalized_issue.updated_at}")
    print()
    
    # Display changelog
    print("-" * 80)
    print(f"CHANGELOG ({len(normalized_issue.changelog)} entries)")
    print("-" * 80)
    for i, entry in enumerate(normalized_issue.changelog, 1):
        print(f"{i}. [{entry.at}] {entry.field}: '{entry.from_val}' → '{entry.to_val}' (by {entry.by})")
    print()
    
    # Display comments
    print("-" * 80)
    print(f"COMMENTS ({len(normalized_issue.comments)} comments)")
    print("-" * 80)
    for i, comment in enumerate(normalized_issue.comments, 1):
        print(f"{i}. [{comment.created}] {comment.author}:")
        print(f"   {comment.body}")
    print()
    
    # Display fix versions
    print("-" * 80)
    print(f"FIX VERSIONS ({len(normalized_issue.fix_versions)} versions)")
    print("-" * 80)
    for version in normalized_issue.fix_versions:
        status = "Released" if version.released else "Unreleased"
        print(f"- {version.name} ({status})")
        if version.release_date:
            print(f"  Release Date: {version.release_date}")
    print()
    
    # Display issue links
    print("-" * 80)
    print(f"ISSUE LINKS ({len(normalized_issue.issue_links)} links)")
    print("-" * 80)
    for link in normalized_issue.issue_links:
        print(f"- {link.type}: {link.issue_key}")
    print()
    
    # Display sprint history
    print("-" * 80)
    print(f"SPRINT HISTORY ({len(normalized_issue.sprint_history)} sprints)")
    print("-" * 80)
    if normalized_issue.sprint_history:
        for sprint in normalized_issue.sprint_history:
            left_info = f"left at {sprint.left_at}" if sprint.left_at else "still in sprint"
            print(f"- Sprint {sprint.sprint_id}: entered at {sprint.entered_at}, {left_info}")
    else:
        print("No sprint history available")
    print()
    
    print("=" * 80)
    print("Demo completed successfully!")
    print("=" * 80)


if __name__ == '__main__':
    main()
