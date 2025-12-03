"""
Unit tests for JIRA connector configuration module.
"""

import os
import pytest
from pydantic import ValidationError
from src.connector.config import ConnectorConfig, Credentials, load_config_from_env


class TestCredentials:
    """Tests for Credentials model."""
    
    def test_credentials_strips_whitespace(self):
        """Test that credentials strip whitespace from values."""
        creds = Credentials(
            client_id="  test_id  ",
            client_secret="  test_secret  ",
            api_token="  test_token  "
        )
        assert creds.client_id == "test_id"
        assert creds.client_secret == "test_secret"
        assert creds.api_token == "test_token"
    
    def test_credentials_handles_none(self):
        """Test that credentials handle None values."""
        creds = Credentials()
        assert creds.client_id is None
        assert creds.client_secret is None
        assert creds.api_token is None


class TestConnectorConfig:
    """Tests for ConnectorConfig model."""
    
    def test_valid_oauth2_config(self):
        """Test creating valid OAuth2 configuration."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="oauth2",
            credentials=Credentials(
                client_id="test_client",
                client_secret="test_secret"
            ),
            projects=["PROJ1", "PROJ2"],
            webhook_secret="webhook_secret"
        )
        
        assert config.jira_base_url == "https://test.atlassian.net"
        assert config.auth_type == "oauth2"
        assert config.projects == ["PROJ1", "PROJ2"]
        assert config.poll_interval_minutes == 15  # default
        assert config.batch_size == 100  # default
    
    def test_valid_api_token_config(self):
        """Test creating valid API token configuration."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="api_token",
            credentials=Credentials(api_token="test_token"),
            projects=["PROJ1"],
            webhook_secret="webhook_secret"
        )
        
        assert config.auth_type == "api_token"
        assert config.credentials.api_token == "test_token"
    
    def test_base_url_trailing_slash_removed(self):
        """Test that trailing slash is removed from base URL."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net/",
            auth_type="api_token",
            credentials=Credentials(api_token="token"),
            projects=["PROJ1"],
            webhook_secret="secret"
        )
        
        assert config.jira_base_url == "https://test.atlassian.net"
    
    def test_projects_normalized_to_uppercase(self):
        """Test that project keys are normalized to uppercase."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="api_token",
            credentials=Credentials(api_token="token"),
            projects=["proj1", "Proj2", "PROJ3"],
            webhook_secret="secret"
        )
        
        assert config.projects == ["PROJ1", "PROJ2", "PROJ3"]
    
    def test_projects_strips_whitespace(self):
        """Test that project keys strip whitespace."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="api_token",
            credentials=Credentials(api_token="token"),
            projects=["  PROJ1  ", "PROJ2"],
            webhook_secret="secret"
        )
        
        assert config.projects == ["PROJ1", "PROJ2"]
    
    def test_empty_projects_raises_error(self):
        """Test that empty projects list raises validation error."""
        with pytest.raises(ValidationError):
            ConnectorConfig(
                jira_base_url="https://test.atlassian.net",
                auth_type="api_token",
                credentials=Credentials(api_token="token"),
                projects=[],
                webhook_secret="secret"
            )
    
    def test_negative_poll_interval_raises_error(self):
        """Test that negative poll interval raises validation error."""
        with pytest.raises(ValidationError):
            ConnectorConfig(
                jira_base_url="https://test.atlassian.net",
                auth_type="api_token",
                credentials=Credentials(api_token="token"),
                projects=["PROJ1"],
                webhook_secret="secret",
                poll_interval_minutes=-1
            )
    
    def test_validate_oauth2_credentials(self):
        """Test OAuth2 credential validation."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="oauth2",
            credentials=Credentials(
                client_id="test_client",
                client_secret="test_secret"
            ),
            projects=["PROJ1"],
            webhook_secret="secret"
        )
        
        # Should not raise
        config.validate_credentials()
    
    def test_validate_oauth2_missing_credentials_raises_error(self):
        """Test OAuth2 validation fails with missing credentials."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="oauth2",
            credentials=Credentials(client_id="test_client"),  # Missing secret
            projects=["PROJ1"],
            webhook_secret="secret"
        )
        
        with pytest.raises(ValueError, match="OAuth2 authentication requires"):
            config.validate_credentials()
    
    def test_validate_api_token_credentials(self):
        """Test API token credential validation."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="api_token",
            credentials=Credentials(api_token="test_token", email="test@example.com"),
            projects=["PROJ1"],
            webhook_secret="secret"
        )
        
        # Should not raise
        config.validate_credentials()
    
    def test_validate_api_token_missing_credentials_raises_error(self):
        """Test API token validation fails with missing credentials."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="api_token",
            credentials=Credentials(),  # Missing token
            projects=["PROJ1"],
            webhook_secret="secret"
        )
        
        with pytest.raises(ValueError, match="API token authentication requires"):
            config.validate_credentials()


class TestLoadConfigFromEnv:
    """Tests for loading configuration from environment variables."""
    
    def test_load_oauth2_config_from_env(self, monkeypatch):
        """Test loading OAuth2 configuration from environment."""
        monkeypatch.setenv('JIRA_BASE_URL', 'https://test.atlassian.net')
        monkeypatch.setenv('JIRA_AUTH_TYPE', 'oauth2')
        monkeypatch.setenv('JIRA_CLIENT_ID', 'test_client')
        monkeypatch.setenv('JIRA_CLIENT_SECRET', 'test_secret')
        monkeypatch.setenv('JIRA_PROJECTS', 'PROJ1,PROJ2')
        monkeypatch.setenv('WEBHOOK_SECRET', 'webhook_secret')
        
        config = load_config_from_env()
        
        assert config.jira_base_url == 'https://test.atlassian.net'
        assert config.auth_type == 'oauth2'
        assert config.credentials.client_id == 'test_client'
        assert config.credentials.client_secret == 'test_secret'
        assert config.projects == ['PROJ1', 'PROJ2']
        assert config.webhook_secret == 'webhook_secret'
    
    def test_load_api_token_config_from_env(self, monkeypatch):
        """Test loading API token configuration from environment."""
        monkeypatch.setenv('JIRA_BASE_URL', 'https://test.atlassian.net')
        monkeypatch.setenv('JIRA_AUTH_TYPE', 'api_token')
        monkeypatch.setenv('JIRA_API_TOKEN', 'test_token')
        monkeypatch.setenv('JIRA_PROJECTS', 'PROJ1')
        monkeypatch.setenv('WEBHOOK_SECRET', 'webhook_secret')
        
        config = load_config_from_env()
        
        assert config.auth_type == 'api_token'
        assert config.credentials.api_token == 'test_token'
    
    def test_load_config_with_custom_values(self, monkeypatch):
        """Test loading configuration with custom values."""
        monkeypatch.setenv('JIRA_BASE_URL', 'https://test.atlassian.net')
        monkeypatch.setenv('JIRA_AUTH_TYPE', 'api_token')
        monkeypatch.setenv('JIRA_API_TOKEN', 'test_token')
        monkeypatch.setenv('JIRA_PROJECTS', 'PROJ1')
        monkeypatch.setenv('WEBHOOK_SECRET', 'webhook_secret')
        monkeypatch.setenv('POLL_INTERVAL_MINUTES', '30')
        monkeypatch.setenv('BATCH_SIZE', '50')
        monkeypatch.setenv('MAX_RETRIES', '5')
        monkeypatch.setenv('REQUEST_TIMEOUT_SECONDS', '60')
        
        config = load_config_from_env()
        
        assert config.poll_interval_minutes == 30
        assert config.batch_size == 50
        assert config.max_retries == 5
        assert config.request_timeout_seconds == 60
    
    def test_load_config_missing_base_url_raises_error(self, monkeypatch):
        """Test that missing base URL raises error."""
        # Mock load_dotenv to prevent loading from .env file
        monkeypatch.setattr('src.connector.config.load_dotenv', lambda: None)
        monkeypatch.delenv('JIRA_BASE_URL', raising=False)
        
        with pytest.raises(ValueError, match="JIRA_BASE_URL"):
            load_config_from_env()
    
    def test_load_config_missing_projects_raises_error(self, monkeypatch):
        """Test that missing projects raises error."""
        # Mock load_dotenv to prevent loading from .env file
        monkeypatch.setattr('src.connector.config.load_dotenv', lambda: None)
        monkeypatch.setenv('JIRA_BASE_URL', 'https://test.atlassian.net')
        monkeypatch.setenv('JIRA_AUTH_TYPE', 'api_token')
        monkeypatch.setenv('JIRA_API_TOKEN', 'test_token')
        monkeypatch.setenv('JIRA_EMAIL', 'test@example.com')
        monkeypatch.delenv('JIRA_PROJECTS', raising=False)
        monkeypatch.setenv('WEBHOOK_SECRET', 'webhook_secret')
        
        with pytest.raises(ValueError, match="JIRA_PROJECTS"):
            load_config_from_env()
    
    def test_load_config_invalid_auth_type_raises_error(self, monkeypatch):
        """Test that invalid auth type raises error."""
        monkeypatch.setenv('JIRA_BASE_URL', 'https://test.atlassian.net')
        monkeypatch.setenv('JIRA_AUTH_TYPE', 'invalid')
        monkeypatch.setenv('JIRA_PROJECTS', 'PROJ1')
        monkeypatch.setenv('WEBHOOK_SECRET', 'webhook_secret')
        
        with pytest.raises(ValueError, match="JIRA_AUTH_TYPE"):
            load_config_from_env()
