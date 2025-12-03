"""
FastAPI Application for JIRA Analytics PoC.

This module provides the main FastAPI application with webhook endpoints
and other API routes for the JIRA connector service.
"""

import logging
from typing import Dict, Any
from fastapi import FastAPI, Request, HTTPException, status, Header
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager

from src.connector.config import load_config_from_env
from src.connector.client import JiraClient
from src.connector.webhook import WebhookHandler, WebhookSignatureError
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for FastAPI application.
    
    Handles startup and shutdown of resources.
    """
    global config, jira_client, webhook_handler, analytics_store
    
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
        
        logger.info("JIRA Analytics API started successfully")
        
    except Exception as e:
        logger.error(f"Failed to start API: {e}")
        raise
    
    yield
    
    # Shutdown
    logger.info("Shutting down JIRA Analytics API...")
    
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
