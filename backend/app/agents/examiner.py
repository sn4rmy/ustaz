import random
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Attempt, Item
from app.sandbox import Cell, QueryResult, SandboxError, compare, normalize, run_query

FeedbackCode = Literal["correct", "wrong_result", "sql_error"]
MisconceptionTag = Literal[
    "sql_error",
    "wrong_columns",
    "missing_rows",
    "extra_rows",
    "wrong_values",
    "wrong_order",
]

# The student sees at most this many rows of their result.
SHOWN_ROWS = 50


@dataclass
class GradeResult:
    correct: bool
    score: float
    feedback_code: FeedbackCode
    # Result of the student's query, not of the answer key.
    columns: list[str]
    rows: list[tuple[Cell, ...]]
    error: str | None = None
    # Empty for a right answer.
    misconception_tags: list[MisconceptionTag] = field(default_factory=list)


def next_item(db: Session, topic_id: int, user_id: int) -> Item | None:
    items = db.scalars(select(Item).where(Item.topic_id == topic_id)).all()
    if not items:
        return None
    solved = set(
        db.scalars(
            select(Attempt.item_id).where(Attempt.user_id == user_id, Attempt.correct)
        )
    )
    unsolved = [item for item in items if item.id not in solved]
    if not unsolved:
        return random.choice(items)
    easiest = min(item.difficulty for item in unsolved)
    return random.choice([item for item in unsolved if item.difficulty == easiest])


def sorted_cells(row: tuple[Cell, ...]) -> tuple[Cell, ...]:
    # A row may mix text, numbers and NULL, which can't be compared directly.
    return tuple(sorted(row, key=repr))


def diagnose(
    student: QueryResult | SandboxError, reference: QueryResult, ordered: bool
) -> list[MisconceptionTag]:
    # The diagnosis is made by comparing results, like the grade itself: the same
    # answer always gets the same tags, and no LLM can be talked into other ones.
    if isinstance(student, SandboxError):
        return ["sql_error"]
    if compare(student, reference, ordered):
        return []
    if len(student.columns) != len(reference.columns):
        return ["wrong_columns"]

    student_rows = Counter(normalize(row) for row in student.rows)
    reference_rows = Counter(normalize(row) for row in reference.rows)
    if student_rows == reference_rows:
        # compare() said no, so only the order of rows differs.
        return ["wrong_order"]
    # The same values in every row, but in other columns: the columns are swapped.
    if Counter(sorted_cells(row) for row in student_rows.elements()) == Counter(
        sorted_cells(row) for row in reference_rows.elements()
    ):
        return ["wrong_columns"]
    if len(student.rows) == len(reference.rows):
        return ["wrong_values"]

    tags: list[MisconceptionTag] = []
    if reference_rows - student_rows:
        tags.append("missing_rows")
    if student_rows - reference_rows:
        tags.append("extra_rows")
    return tags


def grade(item: Item, answer: str) -> GradeResult:
    # M2 has only sql_query items; they are graded by running the query, no LLM.
    if item.type != "sql_query" or item.fixture is None:
        raise ValueError(f"item {item.id} is not an SQL task")

    # A broken answer key is our bug, so its error is not caught here.
    reference = run_query(item.fixture, item.answer_key)
    try:
        student = run_query(item.fixture, answer)
    except SandboxError as error:
        tags = diagnose(error, reference, item.ordered)
        return GradeResult(False, 0.0, "sql_error", [], [], str(error), tags)

    tags = diagnose(student, reference, item.ordered)
    correct = not tags
    return GradeResult(
        correct=correct,
        score=1.0 if correct else 0.0,
        feedback_code="correct" if correct else "wrong_result",
        columns=student.columns,
        rows=student.rows[:SHOWN_ROWS],
        misconception_tags=tags,
    )
