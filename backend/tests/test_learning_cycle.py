import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.llm import fake
from app.models import AgentTrace, Item
from app.scripts.seed import add_items, create_course
from app.users import create_user

STUDENT = {
    "email": "student@example.com",
    "password": "secret123",
    "name": "Aliya",
    "language": "ru",
}
ADMIN = {"email": "admin@example.com", "password": "admin12345"}
WRONG_ANSWER = "SELECT 1"
# Stops the loop of right answers if the Mentor never moves on.
MAX_TASKS = 20


@dataclass
class Cycle:
    session_id: int
    responses: list[Response]
    learn: dict[str, Any]
    explain: dict[str, Any]
    practice: dict[str, Any]
    item: dict[str, Any]
    hint: dict[str, Any]
    wrong: dict[str, Any]
    review: dict[str, Any]
    right: list[dict[str, Any]]
    after: dict[str, Any]
    progress: dict[str, Any]


@pytest.fixture(autouse=True)
def materials_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "materials_dir", str(tmp_path))


@pytest.fixture
def answer_keys(client: TestClient, test_engine: Engine) -> dict[int, str]:
    # The real demo course from the seed script: 5 topics, notes and items.
    with Session(test_engine) as db:
        course = create_course(db)
        add_items(db, course.id)
        db.flush()
        keys = {}
        for item in db.scalars(select(Item)):
            keys[item.id] = item.answer_key
            # The marker exists only in the stored key, and the notes may hold the
            # same queries as examples, so a leak is searched for by the marker.
            key = item.answer_key.rstrip().rstrip(";")
            item.answer_key = f"{key} /* {marker(item.id)} */"
        db.commit()
    return keys


@pytest.fixture
def llm_inputs(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    # Everything the model gets; the fake model still answers as usual.
    inputs: list[str] = []
    original = fake.generate

    def generate(model: str, system: str, messages: list) -> tuple[str, int, int]:
        inputs.append("\n".join([system, *(m["content"] for m in messages)]))
        return original(model, system, messages)

    monkeypatch.setattr(fake, "generate", generate)
    return inputs


def marker(item_id: int) -> str:
    return f"answer-key-{item_id}"


def login(client: TestClient, email: str, password: str) -> dict[str, str]:
    credentials = {"email": email, "password": password}
    tokens = client.post("/api/auth/login", json=credentials).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def register_student(client: TestClient) -> dict[str, str]:
    assert client.post("/api/auth/register", json=STUDENT).status_code == 201
    return login(client, STUDENT["email"], STUDENT["password"])


def admin_headers(client: TestClient, engine: Engine) -> dict[str, str]:
    with Session(engine) as db:
        create_user(db, ADMIN["email"], ADMIN["password"], "Admin", "ru", role="admin")
        db.commit()
    return login(client, ADMIN["email"], ADMIN["password"])


def run_cycle(
    client: TestClient, headers: dict[str, str], keys: dict[int, str]
) -> Cycle:
    responses: list[Response] = []

    def call(method: str, url: str, body: dict | None = None) -> dict[str, Any]:
        response = client.request(method, url, headers=headers, json=body)
        assert response.status_code in (200, 201), response.text
        responses.append(response)
        return response.json()

    session_id = call("POST", "/api/sessions", {"course_id": 1})["id"]
    base = f"/api/sessions/{session_id}"
    learn = call("POST", f"{base}/next")
    explain = call(
        "POST",
        f"{base}/messages",
        {"content": "Объясни тему", "topic_id": 1, "action": "explain"},
    )
    practice = call("POST", f"{base}/next")
    item = call("POST", f"{base}/items/next", {"topic_id": 1})
    # No action: with an open task and no attempt the Teacher must only hint.
    hint = call("POST", f"{base}/messages", {"content": "Как решить?"})
    wrong = call(
        "POST", f"{base}/attempts", {"item_id": item["id"], "answer": WRONG_ANSWER}
    )
    review = call(
        "POST",
        f"{base}/messages",
        {"content": "Разбери мою ошибку", "action": "review_error"},
    )
    right = []
    while len(right) < MAX_TASKS:
        task = call("POST", f"{base}/items/next", {"topic_id": 1})
        answer = {"item_id": task["id"], "answer": keys[task["id"]]}
        right.append(call("POST", f"{base}/attempts", answer))
        if right[-1]["next"]["action"] != "practice":
            break
    after = call("POST", f"{base}/next")
    progress = call("GET", "/api/progress?course_id=1")
    return Cycle(
        session_id,
        responses,
        learn,
        explain,
        practice,
        item,
        hint,
        wrong,
        review,
        right,
        after,
        progress,
    )


def session_traces(engine: Engine, session_id: int) -> list[AgentTrace]:
    with Session(engine) as db:
        query = select(AgentTrace).where(AgentTrace.session_id == session_id)
        return list(db.scalars(query.order_by(AgentTrace.id)))


def test_full_learning_cycle(
    client: TestClient, answer_keys: dict[int, str], test_engine: Engine
) -> None:
    cycle = run_cycle(client, register_student(client), answer_keys)

    assert cycle.learn["action"] == "learn"
    assert cycle.learn["topic_id"] == 1
    assert cycle.explain["agent"] == "teacher"
    assert cycle.explain["ai_generated"] is True
    assert cycle.practice["action"] == "practice"

    assert cycle.wrong["correct"] is False
    assert cycle.wrong["misconception_tags"]
    assert cycle.wrong["mastery"]["p_after"] < cycle.wrong["mastery"]["p_before"]
    assert cycle.review["agent"] == "teacher"

    assert all(attempt["correct"] for attempt in cycle.right)
    mastery = [attempt["mastery"]["p_after"] for attempt in cycle.right]
    assert mastery == sorted(mastery)
    assert cycle.right[-1]["mastery"]["mastered"] is True
    assert cycle.after == cycle.right[-1]["next"]
    assert cycle.after["action"] == "next_topic"
    assert cycle.after["topic_id"] == 2

    first, second = cycle.progress["topics"][:2]
    assert first["mastered"] is True
    assert first["attempts_count"] == 1 + len(cycle.right)
    assert second["mastered"] is False

    teacher = [
        trace.input
        for trace in session_traces(test_engine, cycle.session_id)
        if trace.agent == "teacher"
    ]
    assert [data["mode"] for data in teacher] == ["explain", "hint", "review_error"]
    assert teacher[1]["task_prompt"] == cycle.item["prompt"]
    assert teacher[2]["student_query"] == WRONG_ANSWER
    assert teacher[2]["misconception_tags"] == cycle.wrong["misconception_tags"]


def test_answer_keys_never_leave_the_server(
    client: TestClient,
    answer_keys: dict[int, str],
    llm_inputs: list[str],
    test_engine: Engine,
) -> None:
    cycle = run_cycle(client, register_student(client), answer_keys)

    teacher_inputs = [
        json.dumps(trace.input)
        for trace in session_traces(test_engine, cycle.session_id)
        if trace.agent == "teacher"
    ]
    texts = [response.text for response in cycle.responses]
    texts += llm_inputs + teacher_inputs
    leaks = [
        marker(item_id)
        for item_id in answer_keys
        for text in texts
        if marker(item_id) in text
    ]

    # The three Teacher messages of the cycle really reached the model.
    assert len(llm_inputs) == 3
    assert leaks == []


def test_every_agent_step_is_traced(
    client: TestClient, answer_keys: dict[int, str], test_engine: Engine
) -> None:
    cycle = run_cycle(client, register_student(client), answer_keys)

    traces = session_traces(test_engine, cycle.session_id)
    steps = Counter(
        (trace.agent, trace.input.get("action") or trace.input.get("mode"))
        for trace in traces
    )
    attempts = 1 + len(cycle.right)

    assert steps == Counter(
        {
            ("teacher", "explain"): 1,
            ("teacher", "hint"): 1,
            ("teacher", "review_error"): 1,
            # Three POST .../next calls, and every attempt asks the Mentor again.
            ("mentor", "plan"): 3 + attempts,
            ("examiner", "next_item"): attempts,
            ("examiner", "grade"): attempts,
            ("mentor", "update"): attempts,
        }
    )
    # Only the Teacher calls the model; the sandbox and the Mentor do not.
    assert all(
        (trace.model is not None) == (trace.agent == "teacher") for trace in traces
    )


def test_admin_endpoints_after_the_cycle(
    client: TestClient, answer_keys: dict[int, str], test_engine: Engine
) -> None:
    student = register_student(client)
    cycle = run_cycle(client, student, answer_keys)
    admin_requests = [
        ("GET", f"/api/admin/traces?session_id={cycle.session_id}", None),
        ("GET", "/api/admin/topics/1/items", None),
        ("POST", "/api/admin/topics/1/items/generate", {"count": 1, "difficulty": 1}),
    ]

    for method, url, body in admin_requests:
        response = client.request(method, url, headers=student, json=body)
        assert response.status_code == 403
        assert response.json() == {"detail": "admin_required"}

    admin = admin_headers(client, test_engine)
    response = client.get(
        f"/api/admin/traces?session_id={cycle.session_id}&limit=100", headers=admin
    )
    assert response.status_code == 200
    traces = response.json()
    assert len(traces) == len(session_traces(test_engine, cycle.session_id))
    assert {trace["user_email"] for trace in traces} == {STUDENT["email"]}
