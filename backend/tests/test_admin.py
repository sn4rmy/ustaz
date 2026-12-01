import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.models import (
    AgentTrace,
    Chunk,
    Course,
    Item,
    Material,
    StudySession,
    Topic,
)
from app.models.course import EMBEDDING_DIM
from app.users import create_user

ADMIN_EMAIL = "admin@example.com"
STUDENT_EMAIL = "student@example.com"
OTHER_EMAIL = "other@example.com"
PASSWORD = "secret123"
ANSWER_KEY = "SELECT name FROM employees /* secret key */"
TRACE_KEYS = {
    "id",
    "session_id",
    "user_email",
    "agent",
    "model",
    "tokens_in",
    "tokens_out",
    "latency_ms",
    "created_at",
    "input",
    "output",
}


@pytest.fixture
def admin(client: TestClient, test_engine: Engine) -> dict[str, str]:
    with Session(test_engine) as db:
        create_user(db, ADMIN_EMAIL, PASSWORD, "Admin", "ru", role="admin")
        db.commit()
    credentials = {"email": ADMIN_EMAIL, "password": PASSWORD}
    tokens = client.post("/api/auth/login", json=credentials).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
def course(test_engine: Engine) -> None:
    with Session(test_engine) as db:
        db.add(Course(title="SQL", language="en"))
        db.flush()
        db.add_all(
            [
                Topic(course_id=1, title="WHERE", position=1),
                Topic(course_id=1, title="Empty", position=2),
            ]
        )
        db.flush()
        db.add_all(
            [
                item(prompt="Harder task", difficulty=2, source="generated"),
                item(prompt="Easy task", difficulty=1, source="bank"),
            ]
        )
        db.commit()


def item(prompt: str, difficulty: int, source: str) -> Item:
    return Item(
        topic_id=1,
        type="sql_query",
        prompt=prompt,
        answer_key=ANSWER_KEY,
        fixture="CREATE TABLE employees (id INTEGER, name TEXT);",
        difficulty=difficulty,
        source=source,
    )


@pytest.fixture
def traces(test_engine: Engine, course: None) -> None:
    with Session(test_engine) as db:
        student = create_user(db, STUDENT_EMAIL, PASSWORD, "Aliya", "ru")
        other = create_user(db, OTHER_EMAIL, PASSWORD, "Bolat", "ru")
        db.flush()
        db.add_all(
            [
                StudySession(user_id=student.id, course_id=1),
                StudySession(user_id=other.id, course_id=1),
            ]
        )
        db.flush()
        db.add_all(
            [
                trace(session_id=1, agent="examiner", model=None),
                trace(session_id=1, agent="teacher", model="gemini-2.5-flash"),
                trace(session_id=2, agent="teacher", model="gemini-2.5-flash"),
            ]
        )
        db.commit()


def trace(session_id: int, agent: str, model: str | None) -> AgentTrace:
    return AgentTrace(
        session_id=session_id,
        agent=agent,
        input={"question": "What is WHERE?"},
        output={"text": "WHERE filters rows."},
        model=model,
        tokens_in=10 if model else 0,
        tokens_out=5 if model else 0,
        latency_ms=120,
    )


def test_admin_sees_items_with_answer_key(
    client: TestClient, admin: dict[str, str], course: None
) -> None:
    response = client.get("/api/admin/topics/1/items", headers=admin)

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": 2,
            "topic_id": 1,
            "type": "sql_query",
            "prompt": "Easy task",
            "answer_key": ANSWER_KEY,
            "difficulty": 1,
            "ordered": False,
            "source": "bank",
        },
        {
            "id": 1,
            "topic_id": 1,
            "type": "sql_query",
            "prompt": "Harder task",
            "answer_key": ANSWER_KEY,
            "difficulty": 2,
            "ordered": False,
            "source": "generated",
        },
    ]


def test_topic_without_items_and_missing_topic(
    client: TestClient, admin: dict[str, str], course: None
) -> None:
    empty = client.get("/api/admin/topics/2/items", headers=admin)
    missing = client.get("/api/admin/topics/99/items", headers=admin)

    assert empty.status_code == 200
    assert empty.json() == []
    assert missing.status_code == 404
    assert missing.json() == {"detail": "topic_not_found"}


def test_traces_newest_first_with_user_email(
    client: TestClient, admin: dict[str, str], traces: None
) -> None:
    response = client.get("/api/admin/traces", headers=admin)

    body = response.json()
    assert response.status_code == 200
    assert [row["id"] for row in body] == [3, 2, 1]
    assert all(set(row) == TRACE_KEYS for row in body)
    teacher_row = body[1]
    del teacher_row["created_at"]
    assert teacher_row == {
        "id": 2,
        "session_id": 1,
        "user_email": STUDENT_EMAIL,
        "agent": "teacher",
        "model": "gemini-2.5-flash",
        "tokens_in": 10,
        "tokens_out": 5,
        "latency_ms": 120,
        "input": {"question": "What is WHERE?"},
        "output": {"text": "WHERE filters rows."},
    }
    assert body[2]["model"] is None


def test_traces_filters_and_pages(
    client: TestClient, admin: dict[str, str], traces: None
) -> None:
    def ids(params: dict) -> list[int]:
        response = client.get("/api/admin/traces", headers=admin, params=params)
        return [row["id"] for row in response.json()]

    assert ids({"session_id": 1}) == [2, 1]
    assert ids({"agent": "teacher"}) == [3, 2]
    assert ids({"session_id": 1, "agent": "examiner"}) == [1]
    assert ids({"limit": 1, "offset": 1}) == [2]


@pytest.mark.parametrize(
    "params",
    [{"agent": "student"}, {"limit": 0}, {"limit": 101}, {"offset": -1}],
    ids=["unknown_agent", "limit_zero", "limit_too_big", "negative_offset"],
)
def test_traces_reject_bad_params(
    client: TestClient, admin: dict[str, str], params: dict
) -> None:
    response = client.get("/api/admin/traces", headers=admin, params=params)

    assert response.status_code == 422


def test_admin_lists_materials_with_chunk_count(
    client: TestClient, admin: dict[str, str], test_engine: Engine, course: None
) -> None:
    with Session(test_engine) as db:
        db.add_all(
            [
                Material(course_id=1, title="Notes", file_path="notes.md"),
                Material(course_id=1, title="Empty", file_path="empty.md"),
            ]
        )
        db.flush()
        db.add_all(
            [
                Chunk(
                    material_id=1,
                    position=i,
                    text="text",
                    embedding=[0.0] * EMBEDDING_DIM,
                )
                for i in range(3)
            ]
        )
        db.commit()

    response = client.get("/api/courses/1/materials", headers=admin)
    missing = client.get("/api/courses/99/materials", headers=admin)

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "title": "Notes", "chunks_count": 3},
        {"id": 2, "title": "Empty", "chunks_count": 0},
    ]
    assert missing.status_code == 404
    assert missing.json() == {"detail": "course_not_found"}
