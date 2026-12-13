from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.providers.base import ProviderError
from app.ai.providers.chat import ChatLLM, ChatTurn, get_chat_llm
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.i18n import DEFAULT_LANGUAGE, get_language, language_label
from app.core.rate_limit import enforce_chat_rate_limit
from app.database.dependencies import get_db
from app.models import ChatMessage, ChatSession, User
from app.schemas.chat import MessageCreate, SessionCreate, SessionDetail, SessionResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])

HISTORY_LIMIT = 20  # most recent messages sent to the model

BASE_PROMPT = (
    "You are a friendly, practical cooking assistant inside a recipe app. Help the user decide what to cook "
    "with the ingredients they have, adapt recipes, suggest substitutions, and explain techniques. "
    "Keep answers concise and well organised. Never suggest ingredients the user said they are allergic to. "
    "If you are unsure about food safety, say so."
)


def build_system_prompt(context: dict, language: str = DEFAULT_LANGUAGE) -> str:
    lines = [BASE_PROMPT]
    if language != DEFAULT_LANGUAGE:
        lines.append(
            f"Always reply in {language_label(language)}, even if the user writes in another language. "
            "Use natural, everyday cooking vocabulary; keep well-known dish names recognisable."
        )
    if context.get("ingredients"):
        lines.append("Ingredients the user has: " + ", ".join(map(str, context["ingredients"])) + ".")
    if context.get("dietary_preferences"):
        lines.append("Dietary preferences: " + ", ".join(map(str, context["dietary_preferences"])) + ".")
    if context.get("allergies"):
        lines.append("ALLERGIES (never include): " + ", ".join(map(str, context["allergies"])) + ".")
    return "\n".join(lines)


def _owned_session(db: Session, session_id: UUID, user: User) -> ChatSession:
    session = db.scalar(select(ChatSession).where(ChatSession.id == session_id, ChatSession.user_id == user.id))
    if session is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return session


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_session(payload: SessionCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ChatSession:
    session = ChatSession(user_id=user.id, title=payload.title, context=payload.context)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[ChatSession]:
    stmt = select(ChatSession).where(ChatSession.user_id == user.id).order_by(ChatSession.updated_at.desc()).limit(100)
    return list(db.scalars(stmt))


@router.get("/sessions/{session_id}", response_model=SessionDetail)
def get_session(session_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> ChatSession:
    return _owned_session(db, session_id, user)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Response:
    db.delete(_owned_session(db, session_id, user))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def get_llm() -> ChatLLM:
    try:
        return get_chat_llm()
    except ProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@router.post("/sessions/{session_id}/messages", dependencies=[Depends(enforce_chat_rate_limit)])
async def send_message(
    session_id: UUID,
    payload: MessageCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    llm: ChatLLM = Depends(get_llm),
    lang: str = Depends(get_language),
) -> StreamingResponse:
    """Store the user's message, then stream the assistant's reply as server-sent events.

    Events: `token` {text}, `done` {message_id}, `error` {detail}.
    """
    session = _owned_session(db, session_id, user)
    if not session.title:
        session.title = payload.content[:60]
    db.add(ChatMessage(session_id=session.id, role="user", content=payload.content))
    db.commit()

    history = list(
        db.scalars(
            select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at.desc()).limit(HISTORY_LIMIT)
        )
    )
    history.reverse()
    turns: list[ChatTurn] = [(m.role, m.content) for m in history if m.role in ("user", "assistant")]
    system_prompt = build_system_prompt(session.context or {}, lang)

    async def events() -> AsyncIterator[str]:
        parts: list[str] = []
        failure: str | None = None
        try:
            async with asyncio.timeout(settings.CHAT_REPLY_TIMEOUT_SECONDS):
                async for text in llm.stream(system_prompt, turns):
                    parts.append(text)
                    yield _sse("token", {"text": text})
        except TimeoutError:
            failure = "The assistant took too long to respond. Please try again."
        except ProviderError as exc:
            failure = str(exc)
        except Exception:  # noqa: BLE001 - never leak internals to the client
            logger.exception("Unexpected chat streaming failure")
            failure = "The assistant ran into a problem. Please try again."
        reply = "".join(parts).strip()
        message_id = None
        if reply:  # keep partial replies so the conversation stays coherent
            message = ChatMessage(session_id=session.id, role="assistant", content=reply)
            db.add(message)
            db.commit()
            message_id = str(message.id)
        if failure:
            yield _sse("error", {"detail": failure})
        else:
            yield _sse("done", {"message_id": message_id})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
