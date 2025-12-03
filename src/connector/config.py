"""
JIRA Connector Configuration Module

This module defines the configuration models and loaders for the JIRA connector.
It handles loading configuration from environment variables and validates the settings.
"""

import os
from typing import Optional, List, Literal
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv


class Credentials(BaseModel):
    """Authentication credentials for JIRA API access."""
    
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    api_token: Optional[str] = None
    email: Optional[str] = None  # Email for API token authentication
    
    @field_validator('client_id', 'client_secret', 'api_token', 'email')
    @classmethod
    def strip_whitespace(cls, v: Optional[str]) -> Optional[str]:
        """Strip whitespace from credential strings."""
        return v.strip() if v else None


class ConnectorConfig(BaseModel):
    """Configuration for the JIRA connector service."""
    
    jira_base_url: str = Field(..., description="Base URL for JIRA instance")
    auth_type: Literal['oauth2', 'api_token'] = Field(..., description="Authentication method")
    credentials: Credentials = Field(..., description="Authentication credentials")
    projects: List[str] = Field(..., description="List of JIRA project keys to sync")
    webhook_secret: str = Field(..., description="Secret for webhook signature validation")
    poll_interval_minutes: int = Field(default=15, description="Interval for delta polling in minutes")
    batch_size: int = Field(default=100, description="Number of issues to fetch per page")
    max_retries: int = Field(default=3, description="Maximum number of retry attempts for failed requests")
    request_timeout_seconds: int = Field(default=30, description="Timeout for HTTP requests in seconds")
    
    @field_validator('jira_base_url')
    @classmethod
    def validate_base_url(cls, v: str) -> str:
        """Ensure base URL doesn't have trailing slash."""
        return v.rstrip('/')
    
    @field_validator('projects')
    @classmethod
    def validate_projects(cls, v: List[str]) -> List[str]:
        """Ensure project keys are uppercase and non-empty."""
        if not v:
            raise ValueError("At least one project must be specified")
        return [p.strip().upper() for p in v if p.strip()]
    
    @field_validator('poll_interval_minutes', 'batch_size', 'max_retries', 'request_timeout_seconds')
    @classmethod
    def validate_positive(cls, v: int) -> int:
        """Ensure numeric values are positive."""
        if v <= 0:
            raise ValueError("Value must be positive")
        return v
    
    def validate_credentials(self) -> None:
        """Validate that appropriate credentials are provided for the auth type."""
        if self.auth_type == 'oauth2':
            if not self.credentials.client_id or not self.credentials.client_secret:
                raise ValueError("OAuth2 authentication requires client_id and client_secret")
        elif self.auth_type == 'api_token':
            if not self.credentials.api_token:
                raise ValueError("API token authentication requires api_token")
            if not self.credentials.email:
                raise ValueError("API token authentication requires email")


def load_config_from_env() -> ConnectorConfig:
    """
    Load connector configuration from environment variables.
    
    Returns:
        ConnectorConfig: Validated configuration object
        
    Raises:
        ValueError: If required environment variables are missing or invalid
    """
    # Load .env file if it exists
    load_dotenv()
    
    # Extract required environment variables
    jira_base_url = os.getenv('JIRA_BASE_URL')
    if not jira_base_url:
        raise ValueError("JIRA_BASE_URL environment variable is required")
    
    auth_type = os.getenv('JIRA_AUTH_TYPE', 'oauth2')
    if auth_type not in ['oauth2', 'api_token']:
        raise ValueError("JIRA_AUTH_TYPE must be 'oauth2' or 'api_token'")
    
    # Parse projects list
    projects_str = os.getenv('JIRA_PROJECTS', '')
    if not projects_str:
        raise ValueError("JIRA_PROJECTS environment variable is required")
    projects = [p.strip() for p in projects_str.split(',') if p.strip()]
    
    webhook_secret = os.getenv('WEBHOOK_SECRET')
    if not webhook_secret:
        raise ValueError("WEBHOOK_SECRET environment variable is required")
    
    # Build credentials object
    credentials = Credentials(
        client_id=os.getenv('JIRA_CLIENT_ID'),
        client_secret=os.getenv('JIRA_CLIENT_SECRET'),
        api_token=os.getenv('JIRA_API_TOKEN'),
        email=os.getenv('JIRA_EMAIL')
    )
    
    # Build config object
    config = ConnectorConfig(
        jira_base_url=jira_base_url,
        auth_type=auth_type,  # type: ignore
        credentials=credentials,
        projects=projects,
        webhook_secret=webhook_secret,
        poll_interval_minutes=int(os.getenv('POLL_INTERVAL_MINUTES', '15')),
        batch_size=int(os.getenv('BATCH_SIZE', '100')),
        max_retries=int(os.getenv('MAX_RETRIES', '3')),
        request_timeout_seconds=int(os.getenv('REQUEST_TIMEOUT_SECONDS', '30'))
    )
    
    # Validate credentials match auth type
    config.validate_credentials()
    
    return config
