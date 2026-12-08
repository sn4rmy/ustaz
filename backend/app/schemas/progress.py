from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class MentorDecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    action: Literal["learn", "practice", "next_topic", "course_done"]
    topic_id: int | None
    topic_title: str | None
    p_known: float | None
    threshold: float


class MasteryChangeOut(BaseModel):
    topic_id: int
    p_before: float
    p_after: float
    mastered: bool
    counted: bool


class TopicProgressOut(BaseModel):
    topic_id: int
    title: str
    position: int
    p_known: float
    attempts_count: int
    mastered: bool


class RecentAttemptOut(BaseModel):
    attempt_id: int
    item_id: int
    topic_id: int
    prompt: str
    correct: bool
    created_at: datetime


class ProgressOut(BaseModel):
    threshold: float
    topics: list[TopicProgressOut]
    recent_attempts: list[RecentAttemptOut]
