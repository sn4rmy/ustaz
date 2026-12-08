from typing import Literal, TypedDict

from app.agents.examiner import GradeResult
from app.agents.mentor import MentorDecision
from app.agents.teacher import Citation, TeacherMode
from app.llm import ChatMessage

# Fields kept in sessions.state between turns. The rest live for one turn.
PERSISTED_FIELDS = (
    "current_topic_id",
    "pending_item_id",
    "last_grade",
    "mastery",
    "explained_topic_ids",
)

# What the student did: one event is one pass through the graph.
Event = Literal["message", "next", "give_item", "attempt"]


class Reply(TypedDict):
    agent: str
    content: str
    citations: list[Citation]


class MasteryChange(TypedDict):
    topic_id: int
    p_before: float
    p_after: float
    mastered: bool
    # False for a repeated attempt at a task: the mastery stays the same.
    counted: bool


class SessionState(TypedDict, total=False):
    student_id: int
    session_id: int
    course_id: int
    language: str
    event: Event
    current_topic_id: int | None
    mode: TeacherMode
    # Snapshot of p_known by topic id, taken by the Mentor when it plans.
    mastery: dict[str, float]
    # Topics the Teacher has explained in this session.
    explained_topic_ids: list[int]
    pending_item_id: int | None
    # Task without an attempt in any session of the student, found by route.
    open_item_id: int | None
    # Last attempt: grade, tags, the student's query and the SQLite error.
    # Never the answer key: the Teacher reads this for review_error.
    last_grade: dict | None
    # Last messages of the session instead of an LLM-written summary.
    history: list[ChatMessage]
    user_message: str
    # Quick action from the interface; the code may override it in route.
    action: TeacherMode | None
    # Input of the attempt event.
    item_id: int
    answer: str
    teacher_output: Reply
    grade: GradeResult
    first_attempt: bool
    mastery_change: MasteryChange
    mentor_decision: MentorDecision
    reply: Reply
