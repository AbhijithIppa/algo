"""
Normalized data models for JIRA issues.

This module defines Pydantic models representing the normalized schema
for JIRA issues, changelogs, comments, sprints, and related entities.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class User(BaseModel):
    """Represents a JIRA user."""
    
    id: str = Field(..., description="User account ID")
    display_name: str = Field(..., description="User display name")
    email: Optional[str] = Field(None, description="User email address")


class ChangelogEntry(BaseModel):
    """Represents a single changelog entry for an issue."""
    
    at: datetime = Field(..., description="Timestamp when the change occurred")
    field: str = Field(..., description="Field that was changed")
    from_val: Optional[str] = Field(None, description="Previous value")
    to_val: Optional[str] = Field(None, description="New value")
    by: str = Field(..., description="User ID who made the change")


class Comment(BaseModel):
    """Represents a comment on an issue."""
    
    id: str = Field(..., description="Comment ID")
    author: str = Field(..., description="Author user ID")
    created: datetime = Field(..., description="Comment creation timestamp")
    body: str = Field(..., description="Comment text content")


class SprintEntry(BaseModel):
    """Represents an issue's association with a sprint."""
    
    sprint_id: int = Field(..., description="Sprint ID")
    entered_at: datetime = Field(..., description="When the issue entered the sprint")
    left_at: Optional[datetime] = Field(None, description="When the issue left the sprint")


class Version(BaseModel):
    """Represents a fix version."""
    
    name: str = Field(..., description="Version name")
    released: bool = Field(default=False, description="Whether the version is released")
    release_date: Optional[str] = Field(None, description="Release date")


class IssueLink(BaseModel):
    """Represents a link between issues."""
    
    type: str = Field(..., description="Link type (blocks, is_blocked_by, relates_to, etc.)")
    issue_key: str = Field(..., description="Related issue key")


class NormalizedIssue(BaseModel):
    """
    Normalized representation of a JIRA issue.
    
    This model provides a consistent schema for JIRA issues regardless of
    the source JIRA instance configuration.
    """
    
    issue_id: str = Field(..., description="Issue key (e.g., PROJ-123)")
    project: str = Field(..., description="Project key")
    type: str = Field(..., description="Issue type (Story, Bug, Task, etc.)")
    summary: str = Field(..., description="Issue summary/title")
    description: str = Field(default="", description="Issue description")
    status: str = Field(..., description="Current status")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")
    reporter: User = Field(..., description="User who reported the issue")
    assignee: Optional[User] = Field(None, description="User assigned to the issue")
    labels: List[str] = Field(default_factory=list, description="Issue labels")
    components: List[str] = Field(default_factory=list, description="Issue components")
    priority: str = Field(default="", description="Issue priority")
    resolution: Optional[str] = Field(None, description="Resolution status")
    changelog: List[ChangelogEntry] = Field(default_factory=list, description="Change history")
    comments: List[Comment] = Field(default_factory=list, description="Issue comments")
    sprint_history: List[SprintEntry] = Field(default_factory=list, description="Sprint associations")
    fix_versions: List[Version] = Field(default_factory=list, description="Fix versions")
    issue_links: List[IssueLink] = Field(default_factory=list, description="Related issues")
    raw_json: Dict[str, Any] = Field(default_factory=dict, description="Original JIRA response")
