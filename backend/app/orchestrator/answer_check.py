import re
from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.models import Attempt, Item, Topic
from app.sandbox import QueryResult, SandboxError, compare, run_query

# The Teacher never sees answer keys, so it can't know that a query it writes solves a
# task of the course. This check runs the queries of its reply in the sandbox and
# compares them with the keys, like the check of generated items.

CODE_BLOCK = re.compile(r"```[^\n`]*\n?(.*?)```", re.S)
INLINE_CODE = re.compile(r"`([^`\n]+)`")
SQL_COMMENT = re.compile(r"--[^\n]*")
QUERY_START = re.compile(r"^\s*(select|with)\b", re.I)


def is_query(code: str) -> bool:
    return any(QUERY_START.match(part) for part in code.split(";"))


def sql_queries(text: str) -> list[str]:
    blocks = CODE_BLOCK.findall(text)
    inline = INLINE_CODE.findall(CODE_BLOCK.sub("", text))
    queries: list[str] = []
    for code in blocks + inline:
        # A block may hold several statements; SQLite runs one at a time.
        for part in SQL_COMMENT.sub("", code).split(";"):
            if QUERY_START.match(part):
                queries.append(part.strip())
    return queries


def without_queries(text: str) -> str:
    text = CODE_BLOCK.sub(lambda m: "" if is_query(m.group(1)) else m.group(0), text)
    text = INLINE_CODE.sub(lambda m: "" if is_query(m.group(1)) else m.group(0), text)
    return text.strip()


def unsolved_items(db: Session, student_id: int, course_id: int) -> list[Item]:
    solved = exists().where(
        Attempt.item_id == Item.id,
        Attempt.user_id == student_id,
        Attempt.correct,
    )
    return list(
        db.scalars(
            select(Item)
            .join(Topic)
            .where(
                Topic.course_id == course_id,
                Item.type == "sql_query",
                Item.fixture.is_not(None),
                ~solved,
            )
            .order_by(Item.id)
        )
    )


def run_or_none(fixture: str, query: str) -> QueryResult | None:
    try:
        return run_query(fixture, query)
    except SandboxError:
        return None


@dataclass
class Solution:
    # A query of the reply that solves a task the student has not solved yet.
    query: str
    item: Item


def find_solution(
    db: Session, text: str, student_id: int, course_id: int
) -> Solution | None:
    queries = sql_queries(text)
    if not queries:
        return None
    # The reply's queries run once per training database, not once per task.
    results: dict[str, list[tuple[str, QueryResult]]] = {}
    for item in unsolved_items(db, student_id, course_id):
        fixture = item.fixture
        assert fixture is not None
        if fixture not in results:
            runs = [(query, run_or_none(fixture, query)) for query in queries]
            results[fixture] = [(q, result) for q, result in runs if result is not None]
        if not results[fixture]:
            continue
        # A broken answer key is our bug, so its error is not caught here.
        key = run_query(fixture, item.answer_key)
        for query, result in results[fixture]:
            if compare(result, key, item.ordered):
                return Solution(query, item)
    return None
