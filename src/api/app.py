"""
FastAPI Application for JIRA Analytics PoC.

This module provides the main FastAPI application with webhook endpoints
and other API routes for the JIRA connector service.
"""

import logging
import uuid
from typing import Dict, Any, Optional
from datetime import datetime
from fastapi import FastAPI, Request, HTTPException, status, Header, BackgroundTasks
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from pydantic import BaseModel

from src.connector.config import load_config_from_env
from src.connector.client import JiraClient
from src.connector.webhook import WebhookHandler, WebhookSignatureError
from src.connector.backfill import BackfillService
from src.storage.analytics_store import AnalyticsStore
from src.storage.db import get_db

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# Global instances (initialized in lifespan)
config = None
jira_client = None
webhook_handler = None
analytics_store = None
backfill_service = None

# Track background tasks
background_tasks_status: Dict[str, Dict[str, Any]] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for FastAPI application.
    
    Handles startup and shutdown of resources.
    """
    global config, jira_client, webhook_handler, analytics_store, backfill_service
    
    # Startup
    logger.info("Starting JIRA Analytics API...")
    
    try:
        # Load configuration
        config = load_config_from_env()
        logger.info(f"Configuration loaded: {config.jira_base_url}")
        
        # Initialize database connection
        db = get_db()
        logger.info("Database connection initialized")
        
        # Initialize analytics store
        analytics_store = AnalyticsStore(db=db)
        logger.info("Analytics store initialized")
        
        # Initialize JIRA client
        jira_client = JiraClient(config)
        logger.info("JIRA client initialized")
        
        # Initialize webhook handler
        webhook_handler = WebhookHandler(
            config=config,
            jira_client=jira_client,
            analytics_store=analytics_store
        )
        logger.info("Webhook handler initialized")
        
        # Initialize backfill service
        backfill_service = BackfillService(
            config=config,
            client=jira_client,
            store=analytics_store
        )
        logger.info("Backfill service initialized")
        
        logger.info("JIRA Analytics API started successfully")
        
    except Exception as e:
        logger.error(f"Failed to start API: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down JIRA Analytics API...")
    
    if backfill_service:
        await backfill_service.close()
        logger.info("Backfill service closed")
    
    if jira_client:
        await jira_client.close()
        logger.info("JIRA client closed")
    
    logger.info("JIRA Analytics API shutdown complete")


# Create FastAPI application
app = FastAPI(
    title="JIRA Analytics PoC API",
    description="API for JIRA data ingestion and analytics",
    version="1.0.0",
    lifespan=lifespan
)


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """
    Middleware to log all HTTP requests.
    
    Requirements: 3.5
    """
    logger.info(
        f"Request: method={request.method}, "
        f"url={request.url.path}, "
        f"client={request.client.host if request.client else 'unknown'}"
    )
    
    try:
        response = await call_next(request)
        
        logger.info(
            f"Response: method={request.method}, "
            f"url={request.url.path}, "
            f"status={response.status_code}"
        )
        
        return response
        
    except Exception as e:
        logger.error(
            f"Request failed: method={request.method}, "
            f"url={request.url.path}, "
            f"error={str(e)}"
        )
        raise


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "JIRA Analytics PoC",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    Returns service health status and JIRA connectivity.
    """
    try:
        # Check JIRA connectivity
        jira_health = await jira_client.health_check()
        
        return {
            "status": "healthy",
            "jira_connection": jira_health.get("status", "unknown"),
            "database": "connected"
        }
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "error": str(e)
            }
        )


@app.post("/webhook")
async def webhook_endpoint(
    request: Request,
    x_hub_signature: str = Header(None, alias="X-Hub-Signature")
):
    """
    Webhook endpoint for receiving JIRA events.
    
    Validates webhook signature, processes event payload, enriches with
    missing data, normalizes issue, and stores to analytics store.
    
    Args:
        request: FastAPI request object
        x_hub_signature: Webhook signature from header
        
    Returns:
        JSON response with processing status
        
    Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 16.4
    """
    try:
        # Read raw payload for signature validation
        raw_payload = await request.body()
        
        # Parse JSON payload
        try:
            payload = await request.json()
        except Exception as e:
            logger.error(f"Failed to parse webhook payload as JSON: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid JSON payload"
            )
        
        # Log webhook receipt
        webhook_event = payload.get('webhookEvent', 'unknown')
        issue_key = None
        
        # Try to extract issue key for logging
        if 'issue' in payload:
            issue_key = payload['issue'].get('key')
        elif 'comment' in payload and 'issue' in payload['comment']:
            issue_key = payload['comment']['issue'].get('key')
        
        logger.info(
            f"Webhook received: event={webhook_event}, "
            f"issue={issue_key}, "
            f"has_signature={x_hub_signature is not None}"
        )
        
        # Process webhook event
        result = await webhook_handler.process_webhook_event(
            payload=payload,
            signature=x_hub_signature,
            raw_payload=raw_payload
        )
        
        # Log delivery status
        logger.info(
            f"Webhook delivery status: "
            f"status={result['status']}, "
            f"event_type={result.get('event_type')}, "
            f"issue_key={result.get('issue_key')}, "
            f"message={result.get('message')}"
        )
        
        # Return appropriate response based on result
        if result['status'] == 'success':
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content=result
            )
        elif result['status'] == 'skipped':
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content=result
            )
        else:
            # Error occurred
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content=result
            )
        
    except WebhookSignatureError as e:
        # Signature validation failed - return 401
        logger.error(f"Webhook signature validation failed: {e}")
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "status": "error",
                "error": "signature_validation_failed",
                "message": "Invalid webhook signature"
            }
        )
        
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
        
    except Exception as e:
        # Unexpected error
        logger.error(
            f"Unexpected error processing webhook: "
            f"error_type={type(e).__name__}, "
            f"error={str(e)}"
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "status": "error",
                "error": type(e).__name__,
                "message": str(e)
            }
        )


@app.get("/status")
async def get_status():
    """
    Get connector status and sync information.
    
    Returns current sync status for all configured projects.
    """
    try:
        # Get all checkpoints
        checkpoints = analytics_store.get_all_checkpoints()
        
        # Format checkpoint data
        projects_status = []
        for checkpoint in checkpoints:
            projects_status.append({
                "project": checkpoint['project'],
                "last_updated_at": checkpoint['last_updated_at'].isoformat() if checkpoint['last_updated_at'] else None,
                "last_sync_at": checkpoint['last_sync_at'].isoformat() if checkpoint['last_sync_at'] else None,
                "sync_type": checkpoint.get('sync_type'),
            })
        
        return {
            "status": "running",
            "configured_projects": config.projects,
            "projects_status": projects_status,
            "supported_webhook_events": webhook_handler.get_supported_events()
        }
        
    except Exception as e:
        logger.error(f"Error getting status: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@app.get("/checkpoint/{project}")
async def get_checkpoint(project: str):
    """
    Get checkpoint timestamp for a specific project.
    
    Args:
        project: Project key
        
    Returns:
        Checkpoint information
    """
    try:
        checkpoint = analytics_store.get_checkpoint(project.upper())
        
        if checkpoint:
            return {
                "project": project.upper(),
                "last_updated_at": checkpoint.isoformat(),
                "exists": True
            }
        else:
            return {
                "project": project.upper(),
                "last_updated_at": None,
                "exists": False
            }
        
    except Exception as e:
        logger.error(f"Error getting checkpoint for {project}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# Request models
class BackfillRequest(BaseModel):
    """Request model for backfill endpoint."""
    project: Optional[str] = None
    jql_filter: Optional[str] = None
    start_at: int = 0


async def _run_backfill_task(
    task_id: str,
    project: Optional[str] = None,
    jql_filter: Optional[str] = None,
    start_at: int = 0
):
    """
    Background task to run backfill operation.
    
    Args:
        task_id: Unique identifier for this task
        project: Optional specific project to backfill (None = all projects)
        jql_filter: Optional JQL filter to apply
        start_at: Starting index for pagination
    """
    global background_tasks_status
    
    try:
        # Update task status to running
        background_tasks_status[task_id] = {
            "status": "running",
            "project": project,
            "started_at": datetime.now().isoformat(),
            "progress": None,
            "error": None
        }
        
        logger.info(f"Starting backfill task {task_id} for project: {project or 'all'}")
        
        # Run backfill
        if project:
            # Backfill specific project
            result = await backfill_service.backfill_project(
                project_key=project.upper(),
                jql_filter=jql_filter,
                start_at=start_at
            )
        else:
            # Backfill all configured projects
            result = await backfill_service.backfill_all_projects()
        
        # Update task status to completed
        background_tasks_status[task_id] = {
            "status": "completed",
            "project": project,
            "started_at": background_tasks_status[task_id]["started_at"],
            "completed_at": datetime.now().isoformat(),
            "result": result,
            "error": None
        }
        
        logger.info(f"Backfill task {task_id} completed successfully")
        
    except Exception as e:
        # Update task status to failed
        error_msg = str(e)
        logger.error(f"Backfill task {task_id} failed: {error_msg}", exc_info=True)
        
        background_tasks_status[task_id] = {
            "status": "failed",
            "project": project,
            "started_at": background_tasks_status[task_id].get("started_at"),
            "failed_at": datetime.now().isoformat(),
            "error": error_msg
        }


@app.post("/backfill")
async def trigger_backfill(
    request: BackfillRequest,
    background_tasks: BackgroundTasks
):
    """
    Trigger manual backfill operation as a background task.
    
    This endpoint initiates a backfill operation that runs in the background,
    allowing the API to remain responsive. The backfill will:
    - Fetch historical JIRA data for specified project(s)
    - Normalize and store issues, changelogs, comments, and sprint history
    - Update checkpoints after each page
    - Provide progress tracking
    
    Args:
        request: BackfillRequest with optional project, jql_filter, and start_at
        background_tasks: FastAPI background tasks manager
        
    Returns:
        JSON response with task ID and status URL
        
    Requirements: 3.1, 3.5
    """
    try:
        # Validate project if specified
        if request.project:
            project_upper = request.project.upper()
            if project_upper not in config.projects:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Project {project_upper} not in configured projects: {config.projects}"
                )
        
        # Generate unique task ID
        task_id = f"backfill_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
        
        # Add background task
        background_tasks.add_task(
            _run_backfill_task,
            task_id=task_id,
            project=request.project,
            jql_filter=request.jql_filter,
            start_at=request.start_at
        )
        
        # Initialize task status
        background_tasks_status[task_id] = {
            "status": "queued",
            "project": request.project,
            "queued_at": datetime.now().isoformat()
        }
        
        logger.info(
            f"Backfill task {task_id} queued: "
            f"project={request.project or 'all'}, "
            f"jql_filter={request.jql_filter}, "
            f"start_at={request.start_at}"
        )
        
        return {
            "status": "queued",
            "task_id": task_id,
            "project": request.project or "all",
            "message": "Backfill task queued successfully",
            "status_url": f"/backfill/status/{task_id}"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error queuing backfill task: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@app.get("/backfill/status/{task_id}")
async def get_backfill_status(task_id: str):
    """
    Get status of a backfill task.
    
    Args:
        task_id: Task identifier returned from POST /backfill
        
    Returns:
        Task status information
    """
    if task_id not in background_tasks_status:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found"
        )
    
    return background_tasks_status[task_id]


if __name__ == "__main__":
    import uvicorn
    
    # Run the application
    uvicorn.run(
        "src.api.app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
