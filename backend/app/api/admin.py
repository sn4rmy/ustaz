import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import AdminUser, DbSession, require_admin
from app.llm import LLMError
from app.models import AgentTrace, Item, StudySession, Topic, User
from app.orchestrator.generation import NoBankItems, generate_topic_items
from app.schemas.admin import (
    AdminItemOut,
    AgentName,
    GenerateItemsIn,
    GenerateItemsOut,
    TraceOut,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)]
)


@router.get("/topics/{topic_id}/items")
def list_topic_items(topic_id: int, db: DbSession) -> list[AdminItemOut]:
    if db.get(Topic, topic_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "topic_not_found")
    items = db.scalars(
        select(Item).where(Item.topic_id == topic_id).order_by(Item.difficulty, Item.id)
    )
    return [AdminItemOut.model_validate(item) for item in items]


@router.post("/topics/{topic_id}/items/generate", status_code=status.HTTP_201_CREATED)
def generate_items(
    topic_id: int, data: GenerateItemsIn, admin: AdminUser, db: DbSession
) -> GenerateItemsOut:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "topic_not_found")
    try:
        result = generate_topic_items(db, topic, data.count, data.difficulty, admin.id)
    except NoBankItems:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no_items") from None
    except LLMError as error:
        logger.warning("Item generation failed, LLM error: %s", error)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "llm_unavailable"
        ) from None
    db.commit()
    return GenerateItemsOut(
        created=[AdminItemOut.model_validate(item) for item in result.created],
        rejected=result.rejected,
    )


@router.get("/traces")
def list_traces(
    db: DbSession,
    session_id: int | None = None,
    agent: AgentName | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[TraceOut]:
    query = (
        select(AgentTrace, User.email)
        .outerjoin(StudySession, StudySession.id == AgentTrace.session_id)
        .outerjoin(User, User.id == StudySession.user_id)
        .order_by(AgentTrace.id.desc())
        .limit(limit)
        .offset(offset)
    )
    if session_id is not None:
        query = query.where(AgentTrace.session_id == session_id)
    if agent is not None:
        query = query.where(AgentTrace.agent == agent)

    return [
        TraceOut(
            id=trace.id,
            session_id=trace.session_id,
            user_email=email,
            agent=trace.agent,
            model=trace.model,
            tokens_in=trace.tokens_in,
            tokens_out=trace.tokens_out,
            latency_ms=trace.latency_ms,
            created_at=trace.created_at,
            input=trace.input,
            output=trace.output,
        )
        for trace, email in db.execute(query)
    ]
