from sqlalchemy.orm import Session

from app.models import Mastery, Topic
from app.student_model.bkt import BktParams, default_params, update


def params_for(topic: Topic) -> BktParams:
    if topic.bkt_params:
        return BktParams(**topic.bkt_params)
    return default_params()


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
