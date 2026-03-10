"""
Stripe Webhook Server

A lightweight FastAPI server to handle Stripe webhook events.

Usage:
    python -m src.api.webhook_server

    Or with uvicorn:
    uvicorn src.api.webhook_server:app --port 8000 --reload
"""

import logging
import os
from datetime import UTC, datetime

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Rate limiter
limiter = Limiter(key_func=get_remote_address)

# Create FastAPI app
app = FastAPI(
    title="Robo-Advisor Webhook API",
    description="Handles Stripe webhook events for billing",
    version="1.0.0",
    docs_url=None if os.getenv("PRODUCTION") else "/docs",  # Disable docs in production
    redoc_url=None if os.getenv("PRODUCTION") else "/redoc",
)

# Add rate limit exception handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS configuration - restrict in production
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",")

# Explicitly list allowed headers for security (avoid "*")
ALLOWED_HEADERS = [
    "Content-Type",
    "Authorization",
    "X-Requested-With",
    "Accept",
    "Origin",
    "Stripe-Signature",  # Required for Stripe webhooks
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["POST", "GET"],
    allow_headers=ALLOWED_HEADERS,
)


# Security headers middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    # Content Security Policy - restrict resource loading
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "font-src 'self'; "
        "connect-src 'self' https://api.stripe.com; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )
    # Strict Transport Security (HTTPS enforcement)
    if os.getenv("ENVIRONMENT", "development").lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.get("/")
@limiter.limit("10/minute")
async def root(request: Request):
    """Health check endpoint."""
    return {"status": "ok", "service": "webhook-server", "timestamp": datetime.now(UTC).isoformat()}


@app.get("/health")
async def health():
    """Health check for load balancers."""
    return {"status": "healthy"}


@app.post("/webhook/stripe")
@limiter.limit("100/minute")
async def stripe_webhook(
    request: Request, stripe_signature: str | None = Header(None, alias="Stripe-Signature")
):
    """
    Handle Stripe webhook events.

    Configure this endpoint in Stripe Dashboard:
    https://dashboard.stripe.com/webhooks

    Events to subscribe to:
    - customer.subscription.created
    - customer.subscription.updated
    - customer.subscription.deleted
    - invoice.paid
    - invoice.payment_failed
    - payment_intent.succeeded
    - charge.refunded
    """
    # Import here to avoid circular imports
    from src.services.stripe_service import get_stripe_service
    from src.services.webhook_handler import WebhookHandler

    # Get raw body
    payload = await request.body()

    if not stripe_signature:
        logger.warning("Missing Stripe-Signature header")
        raise HTTPException(status_code=400, detail="Missing Stripe-Signature header")

    # Verify webhook
    stripe_service = get_stripe_service()
    is_valid, event = stripe_service.verify_webhook(payload, stripe_signature)

    if not is_valid:
        logger.error("Invalid webhook signature")
        raise HTTPException(status_code=400, detail="Invalid signature")

    # Process the event
    event_type = event.get("type")
    event_data = event.get("data", {}).get("object", {})
    event_id = event.get("id")

    logger.info(f"Received webhook event: {event_type} (ID: {event_id})")

    try:
        handler = WebhookHandler()
        result = handler.handle_event(event_type, event_data, event_id)

        return JSONResponse(
            content={"received": True, "event_id": event_id, "result": result}, status_code=200
        )

    except Exception as e:
        logger.error(f"Error processing webhook {event_type}: {e}")
        # Return 200 to prevent Stripe retries for handled errors
        return JSONResponse(
            content={"received": True, "event_id": event_id, "error": str(e)}, status_code=200
        )


# NOTE: Test webhook endpoint removed for security (was /webhook/test)


# Run with uvicorn if called directly
if __name__ == "__main__":
    import uvicorn

    print("=" * 60)
    print("🚀 Starting Stripe Webhook Server")
    print("=" * 60)
    print("\nEndpoints:")
    print("  - Health: http://localhost:8000/health")
    print("  - Stripe Webhook: http://localhost:8000/webhook/stripe")
    print("\nFor local testing with Stripe CLI:")
    print("  stripe listen --forward-to localhost:8000/webhook/stripe")
    print("=" * 60)

    uvicorn.run("src.api.webhook_server:app", host="0.0.0.0", port=8000, reload=True)
