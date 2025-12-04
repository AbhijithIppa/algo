"""
Create a Demo JIRA Project with Real Data

This script creates a complete demo project in your JIRA account with:
- Multiple issues (Epic, Story, Task, Bug)
- Issue links and hierarchy
- Comments and watchers
- Status transitions
- Labels and components

Run this against your real JIRA instance to test the connector.

Usage:
    python create_demo_jira_project.py
"""

import asyncio
import logging
from datetime import datetime, timedelta
import httpx
from src.connector import load_config_from_env

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class JiraProjectCreator:
    """Creates a demo JIRA project with sample data."""
    
    def __init__(self, base_url: str, email: str, api_token: str):
        self.base_url = base_url.rstrip('/')
        self.auth = (email, api_token)
        self.client = httpx.AsyncClient(timeout=30.0)
        self.created_issues = []
    
    async def close(self):
        await self.client.aclose()
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()
    
    async def create_project(self, key: str, name: str) -> dict:
        """Create a new JIRA project or return existing one."""
        logger.info(f"Creating project: {name} ({key})")
        
        # Check if project already exists
        try:
            response = await self.client.get(
                f"{self.base_url}/rest/api/3/project/{key}",
                auth=self.auth
            )
            if response.status_code == 200:
                project = response.json()
                logger.info(f"✓ Project already exists: {project['key']}")
                return project
        except httpx.HTTPStatusError:
            pass  # Project doesn't exist, create it
        
        payload = {
            "key": key,
            "name": name,
            "projectTypeKey": "software",
            "projectTemplateKey": "com.pyxis.greenhopper.jira:gh-simplified-agility-kanban",
            "description": "Demo project for testing JIRA Analytics Connector",
            "leadAccountId": await self.get_current_user_id()
        }
        
        response = await self.client.post(
            f"{self.base_url}/rest/api/3/project",
            json=payload,
            auth=self.auth
        )
        response.raise_for_status()
        project = response.json()
        logger.info(f"✓ Project created: {project['key']}")
        return project
    
    async def get_current_user_id(self) -> str:
        """Get the current user's account ID."""
        response = await self.client.get(
            f"{self.base_url}/rest/api/3/myself",
            auth=self.auth
        )
        response.raise_for_status()
        return response.json()['accountId']
    
    async def get_project_issue_types(self, project_key: str) -> dict:
        """Get available issue types for a project."""
        response = await self.client.get(
            f"{self.base_url}/rest/api/3/project/{project_key}",
            auth=self.auth
        )
        response.raise_for_status()
        project = response.json()
        issue_types = {it['name']: it for it in project.get('issueTypes', [])}
        logger.info(f"Available issue types: {', '.join(issue_types.keys())}")
        return issue_types
    
    async def get_priorities(self) -> dict:
        """Get available priorities."""
        response = await self.client.get(
            f"{self.base_url}/rest/api/3/priority",
            auth=self.auth
        )
        response.raise_for_status()
        priorities = response.json()
        priority_map = {p['name']: p for p in priorities}
        logger.info(f"Available priorities: {', '.join(priority_map.keys())}")
        return priority_map
    
    async def create_issue(self, project_key: str, issue_type: str, summary: str, 
                          description: str = None, priority: str = "Medium",
                          labels: list = None, parent_key: str = None) -> dict:
        """Create a JIRA issue."""
        logger.info(f"Creating {issue_type}: {summary}")
        
        fields = {
            "project": {"key": project_key},
            "summary": summary,
            "issuetype": {"name": issue_type},
            "priority": {"name": priority}
        }
        
        if description:
            fields["description"] = {
                "type": "doc",
                "version": 1,
                "content": [{
                    "type": "paragraph",
                    "content": [{"type": "text", "text": description}]
                }]
            }
        
        if labels:
            fields["labels"] = labels
        
        if parent_key:
            fields["parent"] = {"key": parent_key}
        
        response = await self.client.post(
            f"{self.base_url}/rest/api/3/issue",
            json={"fields": fields},
            auth=self.auth
        )
        response.raise_for_status()
        issue = response.json()
        self.created_issues.append(issue['key'])
        logger.info(f"✓ Created: {issue['key']}")
        return issue
    
    async def add_comment(self, issue_key: str, comment_text: str):
        """Add a comment to an issue."""
        logger.info(f"Adding comment to {issue_key}")
        
        payload = {
            "body": {
                "type": "doc",
                "version": 1,
                "content": [{
                    "type": "paragraph",
                    "content": [{"type": "text", "text": comment_text}]
                }]
            }
        }
        
        response = await self.client.post(
            f"{self.base_url}/rest/api/3/issue/{issue_key}/comment",
            json=payload,
            auth=self.auth
        )
        response.raise_for_status()
        logger.info(f"✓ Comment added to {issue_key}")
    
    async def transition_issue(self, issue_key: str, transition_name: str):
        """Transition an issue to a new status."""
        logger.info(f"Transitioning {issue_key} to {transition_name}")
        
        # Get available transitions
        response = await self.client.get(
            f"{self.base_url}/rest/api/3/issue/{issue_key}/transitions",
            auth=self.auth
        )
        response.raise_for_status()
        transitions = response.json()['transitions']
        
        # Find matching transition
        transition_id = None
        for t in transitions:
            if transition_name.lower() in t['name'].lower():
                transition_id = t['id']
                break
        
        if not transition_id:
            logger.warning(f"Transition '{transition_name}' not found for {issue_key}")
            return
        
        # Perform transition
        response = await self.client.post(
            f"{self.base_url}/rest/api/3/issue/{issue_key}/transitions",
            json={"transition": {"id": transition_id}},
            auth=self.auth
        )
        response.raise_for_status()
        logger.info(f"✓ {issue_key} transitioned to {transition_name}")
    
    async def link_issues(self, inward_key: str, outward_key: str, link_type: str = "Relates"):
        """Create a link between two issues."""
        logger.info(f"Linking {inward_key} -> {outward_key} ({link_type})")
        
        payload = {
            "type": {"name": link_type},
            "inwardIssue": {"key": inward_key},
            "outwardIssue": {"key": outward_key}
        }
        
        response = await self.client.post(
            f"{self.base_url}/rest/api/3/issueLink",
            json=payload,
            auth=self.auth
        )
        response.raise_for_status()
        logger.info(f"✓ Linked {inward_key} -> {outward_key}")
    
    async def add_watcher(self, issue_key: str, account_id: str):
        """Add a watcher to an issue."""
        logger.info(f"Adding watcher to {issue_key}")
        
        response = await self.client.post(
            f"{self.base_url}/rest/api/3/issue/{issue_key}/watchers",
            json=account_id,
            auth=self.auth
        )
        response.raise_for_status()
        logger.info(f"✓ Watcher added to {issue_key}")


async def create_demo_project():
    """Create a complete demo project with realistic data."""
    
    # Load config
    config = load_config_from_env()
    
    # Use first project key from config or generate one
    demo_key = "DEMO"
    demo_name = "Analytics Demo Project"
    
    logger.info("="*60)
    logger.info("JIRA Demo Project Creator")
    logger.info("="*60)
    logger.info(f"Target JIRA: {config.jira_base_url}")
    logger.info(f"Project Key: {demo_key}")
    logger.info(f"Project Name: {demo_name}")
    logger.info("="*60)
    
    async with JiraProjectCreator(
        config.jira_base_url,
        config.credentials.email,
        config.credentials.api_token
    ) as creator:
        
        try:
            # Get current user
            user_id = await creator.get_current_user_id()
            
            # Create project
            project = await creator.create_project(demo_key, demo_name)
            
            # Get available issue types and priorities
            logger.info("\n" + "="*60)
            logger.info("Checking available issue types and priorities...")
            logger.info("="*60)
            issue_types = await creator.get_project_issue_types(demo_key)
            priorities = await creator.get_priorities()
            
            # Map to available types
            epic_type = "Epic" if "Epic" in issue_types else "Task"
            story_type = "Story" if "Story" in issue_types else "Task"
            task_type = "Task"
            bug_type = "Bug" if "Bug" in issue_types else "Task"
            
            # Map priorities (use what's available)
            def get_priority(preferred: str) -> str:
                if preferred in priorities:
                    return preferred
                # Fallback mapping
                fallbacks = {
                    "Critical": ["Highest", "High", "Medium"],
                    "High": ["Highest", "Medium", "Low"],
                    "Medium": ["Low", "High"],
                    "Low": ["Lowest", "Medium"]
                }
                for fallback in fallbacks.get(preferred, []):
                    if fallback in priorities:
                        return fallback
                # Return first available priority
                return list(priorities.keys())[0] if priorities else "Medium"
            
            logger.info(f"Using: Epic={epic_type}, Story={story_type}, Task={task_type}, Bug={bug_type}")
            
            logger.info("\n" + "="*60)
            logger.info("Creating Issues...")
            logger.info("="*60)
            
            # Create Epic (or Task if Epic not available)
            epic = await creator.create_issue(
                demo_key, epic_type, 
                "User Authentication System",
                "Implement complete user authentication with OAuth2 and JWT",
                priority=get_priority("High"),
                labels=["security", "backend"]
            )
            
            # Create Stories under Epic (use parent only if Epic type exists)
            parent_key = epic['key'] if epic_type == "Epic" else None
            
            story1 = await creator.create_issue(
                demo_key, story_type,
                "Implement OAuth2 login flow",
                "As a user, I want to log in using OAuth2 providers (Google, GitHub)",
                priority=get_priority("High"),
                labels=["security", "oauth"],
                parent_key=parent_key
            )
            
            story2 = await creator.create_issue(
                demo_key, story_type,
                "Add JWT token management",
                "As a developer, I need JWT tokens for API authentication",
                priority=get_priority("High"),
                labels=["security", "jwt"],
                parent_key=parent_key
            )
            
            story3 = await creator.create_issue(
                demo_key, story_type,
                "Create user profile page",
                "As a user, I want to view and edit my profile information",
                priority=get_priority("Medium"),
                labels=["frontend", "ui"],
                parent_key=parent_key
            )
            
            # Create Tasks
            task1 = await creator.create_issue(
                demo_key, task_type,
                "Set up OAuth2 client configuration",
                "Configure OAuth2 clients for Google and GitHub",
                priority=get_priority("High"),
                labels=["configuration"]
            )
            
            task2 = await creator.create_issue(
                demo_key, task_type,
                "Design database schema for users",
                "Create tables for users, sessions, and tokens",
                priority=get_priority("High"),
                labels=["database", "backend"]
            )
            
            task3 = await creator.create_issue(
                demo_key, task_type,
                "Write API documentation",
                "Document all authentication endpoints",
                priority=get_priority("Medium"),
                labels=["documentation"]
            )
            
            # Create Bugs
            bug1 = await creator.create_issue(
                demo_key, bug_type,
                "Login button not responsive on mobile",
                "The login button doesn't work on iOS Safari",
                priority=get_priority("High"),
                labels=["frontend", "mobile", "urgent"]
            )
            
            bug2 = await creator.create_issue(
                demo_key, bug_type,
                "Session timeout not working correctly",
                "Users remain logged in after session expiry",
                priority=get_priority("Critical"),
                labels=["security", "backend", "critical"]
            )
            
            logger.info("\n" + "="*60)
            logger.info("Adding Comments...")
            logger.info("="*60)
            
            # Add comments
            await creator.add_comment(
                story1['key'],
                "Started implementation. Google OAuth is working, GitHub in progress."
            )
            
            await creator.add_comment(
                story1['key'],
                "GitHub OAuth completed. Running tests now."
            )
            
            await creator.add_comment(
                bug1['key'],
                "Reproduced on iPhone 12 with iOS 15. Investigating CSS issues."
            )
            
            await creator.add_comment(
                bug2['key'],
                "This is a critical security issue. Prioritizing for immediate fix."
            )
            
            logger.info("\n" + "="*60)
            logger.info("Transitioning Issues...")
            logger.info("="*60)
            
            # Transition some issues
            await creator.transition_issue(story1['key'], "In Progress")
            await asyncio.sleep(1)
            
            await creator.transition_issue(task1['key'], "In Progress")
            await asyncio.sleep(1)
            
            await creator.transition_issue(task1['key'], "Done")
            await asyncio.sleep(1)
            
            await creator.transition_issue(bug2['key'], "In Progress")
            
            logger.info("\n" + "="*60)
            logger.info("Linking Issues...")
            logger.info("="*60)
            
            # Create issue links
            await creator.link_issues(story1['key'], task1['key'], "Relates")
            await creator.link_issues(story2['key'], task2['key'], "Relates")
            await creator.link_issues(bug1['key'], story3['key'], "Relates")
            await creator.link_issues(bug2['key'], story2['key'], "Blocks")
            
            logger.info("\n" + "="*60)
            logger.info("Adding Watchers...")
            logger.info("="*60)
            
            # Add watchers
            await creator.add_watcher(bug2['key'], user_id)
            await creator.add_watcher(story1['key'], user_id)
            
            logger.info("\n" + "="*60)
            logger.info("✓ Demo Project Created Successfully!")
            logger.info("="*60)
            logger.info(f"\nProject URL: {config.jira_base_url}/browse/{demo_key}")
            logger.info(f"\nCreated Issues:")
            for issue_key in creator.created_issues:
                logger.info(f"  - {config.jira_base_url}/browse/{issue_key}")
            
            logger.info("\n" + "="*60)
            logger.info("Next Steps:")
            logger.info("="*60)
            logger.info("1. Visit your JIRA project to see the created issues")
            logger.info("2. Update your .env file with:")
            logger.info(f"   JIRA_PROJECTS={demo_key}")
            logger.info("3. Run the connector to sync this data:")
            logger.info("   python main.py")
            logger.info("4. Check the database and search index")
            logger.info("="*60)
            
        except httpx.HTTPStatusError as e:
            logger.error(f"HTTP Error: {e.response.status_code}")
            logger.error(f"Response: {e.response.text}")
            raise
        except Exception as e:
            logger.error(f"Error: {e}", exc_info=True)
            raise


if __name__ == "__main__":
    asyncio.run(create_demo_project())
