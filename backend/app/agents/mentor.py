from dataclasses import dataclass
from typing import Literal

from app.student_model import TopicMastery

# Spaced review (FSRS) will be one more action and one more branch in decide.
MentorAction = Literal["learn", "practice", "next_topic", "course_done"]


@dataclass
class MentorDecision:
    action: MentorAction
    topic_id: int | None
    topic_title: str | None
    p_known: float | None
    threshold: float


def decide(
    topics: list[TopicMastery],
    explained_topic_ids: list[int],
    current_topic_id: int | None,
    threshold: float,
) -> MentorDecision:
    unmastered = [topic for topic in topics if topic.p_known < threshold]
    current = next(
        (topic for topic in topics if topic.topic_id == current_topic_id), None
    )
    if current is None and unmastered:
        current = unmastered[0]
    if current is None:
        return MentorDecision("course_done", None, None, None, threshold)

    if current.topic_id not in explained_topic_ids and current.attempts_count == 0:
        return suggest("learn", current, threshold)
    if current.p_known < threshold:
        return suggest("practice", current, threshold)
    # Gaps left in earlier topics come first, so it is not always the next position.
    if unmastered:
        return suggest("next_topic", unmastered[0], threshold)
    return MentorDecision("course_done", None, None, None, threshold)


def suggest(
    action: MentorAction, topic: TopicMastery, threshold: float
) -> MentorDecision:
    return MentorDecision(action, topic.topic_id, topic.title, topic.p_known, threshold)
