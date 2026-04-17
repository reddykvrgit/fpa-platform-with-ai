"""AI Financial Assistant endpoints - Q&A, variance, scenarios, agentic actions."""
import time
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import User, AIConversation, AIMessage, AIAction, AIActionStatus, VarianceNarrative
from app.agents.fpa_agent import run_fpa_query, generate_variance_commentary

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    current_page: Optional[str] = None
    financial_context: Optional[dict] = None


class MessageFeedback(BaseModel):
    thumbs_up: bool


class VarianceRequest(BaseModel):
    fiscal_year: int
    fiscal_period: int
    plan_version_id: Optional[str] = None
    tone: str = "executive_summary"


class ActionConfirmRequest(BaseModel):
    action_id: str
    confirmed: bool


@router.post("/chat")
async def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Main AI Q&A endpoint. Maintains conversation history."""
    start = time.time()

    # Get or create conversation
    if payload.conversation_id:
        result = await db.execute(
            select(AIConversation).where(
                AIConversation.id == payload.conversation_id,
                AIConversation.tenant_id == current_user.tenant_id,
            )
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise HTTPException(404, "Conversation not found")
    else:
        conversation = AIConversation(
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            title=payload.message[:60] + ("..." if len(payload.message) > 60 else ""),
            context_page=payload.current_page,
        )
        db.add(conversation)
        await db.flush()

    # Fetch history
    history_result = await db.execute(
        select(AIMessage)
        .where(AIMessage.conversation_id == conversation.id)
        .order_by(AIMessage.created_at)
        .limit(20)
    )
    history = [{"role": m.role, "content": m.content} for m in history_result.scalars().all()]

    # Save user message
    user_msg = AIMessage(
        conversation_id=conversation.id,
        tenant_id=current_user.tenant_id,
        role="user",
        content=payload.message,
    )
    db.add(user_msg)

    # Run agent
    result = await run_fpa_query(
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        query=payload.message,
        conversation_history=history,
        financial_context=payload.financial_context,
        current_page=payload.current_page,
    )

    latency_ms = int((time.time() - start) * 1000)

    # Save assistant message
    assistant_msg = AIMessage(
        conversation_id=conversation.id,
        tenant_id=current_user.tenant_id,
        role="assistant",
        content=result["response"],
        data_sources=result.get("data_sources"),
        chart_data=result.get("chart_data"),
        latency_ms=latency_ms,
    )
    db.add(assistant_msg)
    await db.flush()

    response_payload = {
        "conversation_id": conversation.id,
        "message_id": assistant_msg.id,
        "response": result["response"],
        "chart_data": result.get("chart_data"),
        "data_sources": result.get("data_sources", []),
        "latency_ms": latency_ms,
    }

    # Include action proposal if present
    if result.get("action_proposal"):
        # Create AI action record
        action = AIAction(
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            conversation_id=conversation.id,
            action_type=result["action_proposal"].get("change_type", "bulk_update"),
            description=result["action_proposal"].get("action_description", "Bulk plan update"),
            preview_data=result["action_proposal"],
            status=AIActionStatus.PROPOSED,
        )
        db.add(action)
        await db.flush()
        response_payload["action_proposal"] = {
            **result["action_proposal"],
            "action_id": action.id,
        }

    return response_payload


@router.post("/conversations/{conversation_id}/messages/{message_id}/feedback")
async def message_feedback(
    conversation_id: str,
    message_id: str,
    payload: MessageFeedback,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AIMessage).where(
            AIMessage.id == message_id,
            AIMessage.tenant_id == current_user.tenant_id,
        )
    )
    msg = result.scalar_one_or_none()
    if not msg:
        raise HTTPException(404, "Message not found")
    msg.thumbs_up = payload.thumbs_up
    return {"status": "ok"}


@router.get("/conversations")
async def list_conversations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(AIConversation)
        .where(
            AIConversation.tenant_id == current_user.tenant_id,
            AIConversation.user_id == current_user.id,
            AIConversation.is_active == True,
        )
        .order_by(AIConversation.created_at.desc())
        .limit(50)
    )
    convos = result.scalars().all()
    return [{"id": c.id, "title": c.title, "created_at": c.created_at} for c in convos]


@router.post("/variance-commentary")
async def generate_commentary(
    payload: VarianceRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate automated variance commentary for a closed period."""
    # In production: fetch actual financial data from gold_metrics
    financial_data = {
        "period": f"FY{payload.fiscal_year} P{payload.fiscal_period}",
        "revenue_actuals": 0,
        "revenue_budget": 0,
        "note": "Financial data would be fetched from gold_metrics in production",
    }

    narrative = await generate_variance_commentary(
        tenant_id=current_user.tenant_id,
        fiscal_year=payload.fiscal_year,
        fiscal_period=payload.fiscal_period,
        financial_data=financial_data,
        tone=payload.tone,
    )

    # Save to DB
    vn = VarianceNarrative(
        tenant_id=current_user.tenant_id,
        fiscal_year=payload.fiscal_year,
        fiscal_period=payload.fiscal_period,
        plan_version_id=payload.plan_version_id,
        content=narrative,
        tone=payload.tone,
    )
    db.add(vn)
    await db.flush()

    return {"narrative_id": vn.id, "content": narrative, "tone": payload.tone}


@router.post("/actions/{action_id}/confirm")
async def confirm_action(
    action_id: str,
    payload: ActionConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Confirm or reject a proposed agentic action."""
    result = await db.execute(
        select(AIAction).where(
            AIAction.id == action_id,
            AIAction.tenant_id == current_user.tenant_id,
            AIAction.status == AIActionStatus.PROPOSED,
        )
    )
    action = result.scalar_one_or_none()
    if not action:
        raise HTTPException(404, "Action not found or already processed")

    if payload.confirmed:
        action.status = AIActionStatus.CONFIRMED
        # In production: execute the bulk update via planning service
        action.status = AIActionStatus.EXECUTED
        return {"status": "executed", "cells_modified": action.cells_modified}
    else:
        action.status = AIActionStatus.REJECTED
        return {"status": "rejected"}
