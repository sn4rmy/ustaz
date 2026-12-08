from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.api.sessions import get_own_session, save_state, turn_state
from app.models import Item, Topic
from app.orchestrator.graph import run_turn
from app.ratelimit import limit_by_user
from app.sandbox import describe
from app.schemas.item import AttemptCreate, AttemptOut, ItemOut, NextItemRequest
from app.schemas.progress import MasteryChangeOut, MentorDecisionOut

router = APIRouter(
    prefix="/sessions", tags=["items"], dependencies=[Depends(limit_by_user)]
)


# The answer key is left out here, and this is the only way an item leaves the API.
def to_item_out(item: Item) -> ItemOut:
    return ItemOut(
        id=item.id,
        topic_id=item.topic_id,
        type=item.type,
        prompt=item.prompt,
        table_schema=describe(item.fixture) if item.fixture else [],
        difficulty=item.difficulty,
        source=item.source,
    )


@router.post("/{session_id}/items/next")
def next_item(
    session_id: int, data: NextItemRequest, user: CurrentUser, db: DbSession
) -> ItemOut:
    session = get_own_session(db, session_id, user.id, lock=True)
    topic = db.get(Topic, data.topic_id)
    if topic is None or topic.course_id != session.course_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "topic_not_found")

    state = turn_state(session, user, "give_item")
    state["current_topic_id"] = topic.id
    result = run_turn(db, state)
    item_id = result["pending_item_id"]
    if item_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no_items")
    save_state(session, result)
    db.commit()
    return to_item_out(db.get_one(Item, item_id))


@router.post("/{session_id}/attempts", status_code=status.HTTP_201_CREATED)
def create_attempt(
    session_id: int, data: AttemptCreate, user: CurrentUser, db: DbSession
) -> AttemptOut:
    session = get_own_session(db, session_id, user.id, lock=True)
    item = db.scalar(
        select(Item)
        .join(Topic)
        .where(Item.id == data.item_id, Topic.course_id == session.course_id)
    )
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "item_not_found")
    # Only the task the Examiner gave in this session can be answered. After a right
    # answer it is closed, and so is a task replaced by another one.
    if item.id != session.state.get("pending_item_id"):
        raise HTTPException(status.HTTP_409_CONFLICT, "item_not_open")

    # No LLM call here, so attempts don't count toward the daily message limit.
    state = turn_state(session, user, "attempt")
    state["item_id"] = item.id
    state["answer"] = data.answer
    result = run_turn(db, state)
    save_state(session, result)
    db.commit()

    grade = result["grade"]
    return AttemptOut(
        attempt_id=result["last_grade"]["attempt_id"],
        correct=grade.correct,
        score=grade.score,
        feedback_code=grade.feedback_code,
        columns=grade.columns,
        rows=[list(row) for row in grade.rows],
        error=grade.error,
        misconception_tags=grade.misconception_tags,
        mastery=MasteryChangeOut(**result["mastery_change"]),
        next=MentorDecisionOut.model_validate(result["mentor_decision"]),
    )
