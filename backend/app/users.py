from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Subscription, User
from app.security import hash_password


def create_user(
    db: Session,
    email: str,
    password: str,
    name: str,
    language: str,
    role: str = "student",
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(password),
        name=name,
        language=language,
        role=role,
    )
    db.add(user)
    # Gives user.id, and raises IntegrityError here if the e-mail is taken.
    db.flush()
    db.add(Subscription(user_id=user.id, plan="free", status="active", provider="none"))
    return user


def get_plan(db: Session, user_id: int) -> str:
    subscription = db.scalar(
        select(Subscription).where(Subscription.user_id == user_id)
    )
    if subscription is None:
        return "free"
    # Paddle ends a subscription with a webhook; the mock has no provider to do it,
    # so its paid period is checked here.
    period_end = subscription.current_period_end
    if (
        subscription.provider == "mock"
        and period_end
        and period_end < datetime.now(UTC)
    ):
        return "free"
    return subscription.plan
