from __future__ import annotations

import json
import logging

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, Request, status
from fastapi.responses import PlainTextResponse

from app.core.config import settings
from app.core.security import verify_meta_signature
from app.database import async_session_factory
from app.services.instagram_service import process_instagram_webhook_payload

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/instagram", tags=["instagram"])


@router.get(
    "/webhook",
    summary="Meta Instagram webhook verification",
    response_class=PlainTextResponse,
)
async def verify_instagram_webhook(
    hub_mode: str = Query(alias="hub.mode"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
    hub_challenge: str = Query(alias="hub.challenge"),
) -> PlainTextResponse:
    """
    Respond to Meta's subscription verification challenge.

    Meta sends ``hub.verify_token``; we echo ``hub.challenge`` when it matches
    ``settings.INSTAGRAM_WEBHOOK_VERIFY_TOKEN``.
    """
    if hub_mode != "subscribe":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid hub.mode.",
        )

    if hub_verify_token != settings.INSTAGRAM_WEBHOOK_VERIFY_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook verify token mismatch.",
        )

    return PlainTextResponse(content=hub_challenge)


@router.post(
    "/webhook",
    summary="Receive Instagram messaging events",
    status_code=status.HTTP_200_OK,
)
async def receive_instagram_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
) -> dict[str, str]:
    """
    Verify, acknowledge and enqueue live Instagram DM events.

    Meta expects a fast 200 and retries slow deliveries, so the LLM extraction runs
    after the response is sent. Duplicate deliveries are dropped by message id.
    """
    raw_body = await request.body()

    if not verify_meta_signature(raw_body, x_hub_signature_256, settings.META_APP_SECRET):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature.",
        )

    try:
        payload = json.loads(raw_body)
    except ValueError as exc:
        logger.warning("Invalid Instagram webhook JSON payload: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON payload.",
        ) from exc

    background_tasks.add_task(process_webhook_in_background, payload)
    return {"status": "accepted"}


async def process_webhook_in_background(payload: dict) -> None:
    """Run webhook processing in its own session, outside the request lifecycle."""
    async with async_session_factory() as session:
        try:
            await process_instagram_webhook_payload(session, payload)
        except Exception:
            logger.exception("Instagram webhook processing failed.")
            await session.rollback()
