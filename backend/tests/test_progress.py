import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Course, Item, Topic
from app.student_model import default_params

STUDENT = {
    "email": "student@example.com",
    "password": "secret123",
    "name": "Aliya",
    "language": "ru",
}
FIXTURE = """
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, salary INTEGER);
INSERT INTO employees VALUES (1, 'Aliya', 300), (2, 'Bolat', 500);
"""
ANSWER_KEY = "SELECT name FROM employees WHERE salary > 350"
RIGHT = "SELECT name FROM employees WHERE salary >= 400"
WRONG = "SELECT name FROM employees"
# Easy to tell apart from the default parameters in the response.
OWN_PARAMS = {"prior": 0.2, "learn": 0.1, "guess": 0.2, "slip": 0.1}


@pytest.fixture
def headers(client: TestClient, test_engine: Engine) -> dict[str, str]:
    with Session(test_engine) as db:
        db.add_all(
            [Course(title="SQL", language="en"), Course(title="Other", language="en")]
        )
        db.flush()
        # Added out of order: the response must follow position.
        db.add_all(
            [
                Topic(course_id=1, title="ORDER BY", position=2, bkt_params=OWN_PARAMS),
                Topic(course_id=1, title="WHERE", position=1),
                Topic(course_id=2, title="Other", position=1),
            ]
        )
        db.flush()
        db.add_all(
            [
                Item(
                    topic_id=topic_id,
                    type="sql_query",
                    prompt=prompt,
                    answer_key=ANSWER_KEY,
                    fixture=FIXTURE,
                )
                for topic_id, prompt in [(1, "Task one"), (3, "Other course task")]
            ]
        )
        db.commit()

    client.post("/api/auth/register", json=STUDENT)
    credentials = {"email": STUDENT["email"], "password": STUDENT["password"]}
    tokens = client.post("/api/auth/login", json=credentials).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def answer(
    client: TestClient, headers: dict[str, str], course_id: int, topic_id: int, sql: str
) -> dict:
    session_id = client.post(
        "/api/sessions", headers=headers, json={"course_id": course_id}
    ).json()["id"]
    item = client.post(
        f"/api/sessions/{session_id}/items/next",
        headers=headers,
        json={"topic_id": topic_id},
    ).json()
    response = client.post(
        f"/api/sessions/{session_id}/attempts",
        headers=headers,
        json={"item_id": item["id"], "answer": sql},
    )
    return response.json()


def test_progress_before_any_attempt(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.get("/api/progress?course_id=1", headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "threshold": settings.mastery_threshold,
        "topics": [
            {
                "topic_id": 2,
                "title": "WHERE",
                "position": 1,
                "p_known": default_params().prior,
                "attempts_count": 0,
                "mastered": False,
            },
            {
                "topic_id": 1,
                "title": "ORDER BY",
                "position": 2,
                "p_known": OWN_PARAMS["prior"],
                "attempts_count": 0,
                "mastered": False,
            },
        ],
        "recent_attempts": [],
    }


def test_progress_after_attempts(client: TestClient, headers: dict[str, str]) -> None:
    answer(client, headers, 1, 1, WRONG)
    # Another session, the same task: the retry does not change the mastery.
    last = answer(client, headers, 1, 1, RIGHT)
    answer(client, headers, 2, 3, RIGHT)

    body = client.get("/api/progress?course_id=1", headers=headers).json()

    order_by = body["topics"][1]
    assert order_by["p_known"] == last["mastery"]["p_after"]
    assert last["mastery"]["counted"] is False
    assert order_by["attempts_count"] == 1
    assert body["topics"][0]["attempts_count"] == 0
    # Only this course, the newest first.
    assert [
        (a["attempt_id"], a["item_id"], a["topic_id"], a["prompt"], a["correct"])
        for a in body["recent_attempts"]
    ] == [(2, 1, 1, "Task one", True), (1, 1, 1, "Task one", False)]


def test_progress_of_missing_course(
    client: TestClient, headers: dict[str, str]
) -> None:
    assert client.get("/api/progress?course_id=99", headers=headers).status_code == 404
    assert client.get("/api/progress", headers=headers).status_code == 422
