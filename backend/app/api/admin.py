from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select

from app.api.deps import DbSession, require_admin
from app.models import AgentTrace, Item, StudySession, Topic, User
from app.schemas.admin import AdminItemOut, AgentName, TraceOut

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
        .join(StudySession, StudySession.id == AgentTrace.session_id)
        .join(User, User.id == StudySession.user_id)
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
