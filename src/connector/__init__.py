"""
JIRA Connector Package

This package provides functionality for connecting to JIRA, authenticating,
and fetching issue data.
"""

from .config import ConnectorConfig, Credentials, load_config_from_env
from .auth import JiraAuthenticator

__all__ = [
    'ConnectorConfig',
    'Credentials',
    'load_config_from_env',
    'JiraAuthenticator',
]
