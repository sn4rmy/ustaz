from fastapi import APIRouter
from sqlalchemy import select

from app.api.courses import get_course
from app.api.deps import CurrentUser, DbSession
from app.config import settings
from app.models import Attempt, Item, Topic
from app.schemas.progress import ProgressOut, RecentAttemptOut, TopicProgressOut
from app.student_model import course_mastery

router = APIRouter(prefix="/progress", tags=["progress"])

RECENT_ATTEMPTS = 20


@router.get("")
def read_progress(course_id: int, user: CurrentUser, db: DbSession) -> ProgressOut:
    get_course(db, course_id)
    threshold = settings.mastery_threshold
    topics = [
        TopicProgressOut(
            topic_id=topic.topic_id,
            title=topic.title,
            position=topic.position,
            p_known=topic.p_known,
            attempts_count=topic.attempts_count,
            mastered=topic.p_known >= threshold,
        )
        for topic in course_mastery(db, user.id, course_id)
    ]
    rows = db.execute(
        select(Attempt, Item)
        .join(Item, Item.id == Attempt.item_id)
        .join(Topic, Topic.id == Item.topic_id)
        .where(Attempt.user_id == user.id, Topic.course_id == course_id)
        .order_by(Attempt.id.desc())
        .limit(RECENT_ATTEMPTS)
    ).all()
    recent_attempts = [
        RecentAttemptOut(
            attempt_id=attempt.id,
            item_id=item.id,
            topic_id=item.topic_id,
            prompt=item.prompt,
            correct=attempt.correct,
            created_at=attempt.created_at,
        )
        for attempt, item in rows
    ]
    return ProgressOut(
        threshold=threshold, topics=topics, recent_attempts=recent_attempts
    )
