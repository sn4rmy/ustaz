from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Mastery, Topic
from app.student_model.bkt import BktParams, default_params, update


@dataclass
class TopicMastery:
    topic_id: int
    title: str
    position: int
    # The prior of the topic until the first attempt.
    p_known: float
    attempts_count: int


def params_for(topic: Topic) -> BktParams:
    if topic.bkt_params:
        return BktParams(**topic.bkt_params)
    return default_params()


def current_p_known(db: Session, user_id: int, topic_id: int) -> float:
    mastery = db.get(Mastery, (user_id, topic_id))
    if mastery is not None:
        return mastery.p_known
    return params_for(db.get_one(Topic, topic_id)).prior


def update_mastery(
    db: Session, user_id: int, topic_id: int, correct: bool
) -> tuple[float, float]:
    params = params_for(db.get_one(Topic, topic_id))
    mastery = db.get(Mastery, (user_id, topic_id))
    if mastery is None:
        mastery = Mastery(
            user_id=user_id, topic_id=topic_id, p_known=params.prior, attempts_count=0
        )
        db.add(mastery)
    p_before = mastery.p_known
    mastery.p_known = update(p_before, correct, params)
    mastery.attempts_count += 1
    db.flush()
    return p_before, mastery.p_known


def course_mastery(db: Session, user_id: int, course_id: int) -> list[TopicMastery]:
    rows = db.execute(
        select(Topic, Mastery)
        .outerjoin(
            Mastery, (Mastery.topic_id == Topic.id) & (Mastery.user_id == user_id)
        )
        .where(Topic.course_id == course_id)
        .order_by(Topic.position, Topic.id)
    ).all()
    return [
        TopicMastery(
            topic_id=topic.id,
            title=topic.title,
            position=topic.position,
            p_known=mastery.p_known if mastery else params_for(topic).prior,
            attempts_count=mastery.attempts_count if mastery else 0,
        )
        for topic, mastery in rows
    ]
