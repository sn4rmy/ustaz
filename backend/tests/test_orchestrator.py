import ast
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langgraph.errors import GraphRecursionError
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.llm import fake
from app.models import (
    AgentTrace,
    Attempt,
    Course,
    Item,
    Message,
    StudySession,
    Topic,
    UsageDaily,
)
from app.orchestrator.answer_check import sql_queries, without_queries
from app.orchestrator.graph import MAX_STEPS, TurnContext, turn_graph
from app.orchestrator.state import SessionState
from app.rag import add_material

STUDENT = {
    "email": "student@example.com",
    "password": "secret123",
    "name": "Aliya",
    "language": "ru",
}
NOTES = "# WHERE\n\nWHERE keeps only the rows for which the condition is true."
FIXTURE = """
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, salary INTEGER);
INSERT INTO employees VALUES (1, 'Aliya', 300), (2, 'Bolat', 500), (3, 'Dana', 400);
"""
ANSWER_KEY = "SELECT name FROM employees WHERE salary > 350 /* secret key */"
RIGHT = "SELECT name FROM employees WHERE salary >= 400"
WRONG = "SELECT name FROM employees WHERE salary >= 300"
APP_DIR = Path(__file__).resolve().parents[1] / "app"


@pytest.fixture(autouse=True)
def materials_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "materials_dir", str(tmp_path))


@pytest.fixture
def headers(client: TestClient, test_engine: Engine) -> dict[str, str]:
    with Session(test_engine) as db:
        db.add(Course(title="SQL", language="en"))
        db.flush()
        db.add_all(
            [
                Topic(course_id=1, title="WHERE", position=1),
                Topic(course_id=1, title="ORDER BY", position=2),
            ]
        )
        db.flush()
        db.add(
            Item(
                topic_id=1,
                type="sql_query",
                prompt="Rich employees",
                answer_key=ANSWER_KEY,
                fixture=FIXTURE,
            )
        )
        add_material(db, 1, "WHERE notes", "notes.md", NOTES.encode(), None)
        db.commit()

    client.post("/api/auth/register", json=STUDENT)
    credentials = {"email": STUDENT["email"], "password": STUDENT["password"]}
    tokens = client.post("/api/auth/login", json=credentials).json()
    student = {"Authorization": f"Bearer {tokens['access_token']}"}
    client.post("/api/sessions", headers=student, json={"course_id": 1})
    return student


def turn_state(**fields: object) -> SessionState:
    return {
        "student_id": 1,
        "session_id": 1,
        "course_id": 1,
        "language": "ru",
        "current_topic_id": 1,
        "pending_item_id": None,
        **fields,
    }


EVENTS: list[tuple[SessionState, list[str]]] = [
    (
        turn_state(event="message", user_message="What is WHERE?", history=[]),
        ["route", "teacher", "respond"],
    ),
    (turn_state(event="next"), ["route", "mentor_plan", "respond"]),
    (turn_state(event="give_item"), ["route", "examiner_give", "respond"]),
    (
        turn_state(event="attempt", item_id=1, answer=RIGHT),
        ["route", "examiner_grade", "mentor_update", "mentor_plan", "respond"],
    ),
]


@pytest.mark.parametrize(("state", "nodes"), EVENTS)
def test_each_event_has_its_route(
    headers: dict[str, str], test_engine: Engine, state: SessionState, nodes: list[str]
) -> None:
    with Session(test_engine) as db:
        updates = turn_graph.stream(
            state,
            {"recursion_limit": MAX_STEPS},
            context=TurnContext(db),
            stream_mode="updates",
        )
        assert [node for update in updates for node in update] == nodes


@pytest.mark.usefixtures("headers")
def test_step_limit_stops_the_graph(test_engine: Engine) -> None:
    # The attempt has the longest route, 5 steps; a lower limit breaks it.
    state = turn_state(event="attempt", item_id=1, answer=RIGHT)
    with Session(test_engine) as db, pytest.raises(GraphRecursionError):
        turn_graph.invoke(state, {"recursion_limit": 4}, context=TurnContext(db))


def test_next_suggests_to_learn_first_topic(
    client: TestClient, headers: dict[str, str], test_engine: Engine
) -> None:
    response = client.post("/api/sessions/1/next", headers=headers)

    assert response.status_code == 200
    prior = response.json()["p_known"]
    assert response.json() == {
        "action": "learn",
        "topic_id": 1,
        "topic_title": "WHERE",
        "p_known": prior,
        "threshold": settings.mastery_threshold,
    }
    with Session(test_engine) as db:
        trace = db.scalars(select(AgentTrace)).one()
        assert db.scalar(select(func.count()).select_from(UsageDaily)) == 0
    assert (trace.agent, trace.model) == ("mentor", None)
    assert trace.input == {
        "action": "plan",
        "current_topic_id": None,
        "explained_topic_ids": [],
        "mastery": {"1": prior, "2": prior},
    }
    assert trace.output["action"] == "learn"


def test_explanation_is_remembered_but_hint_is_not(
    client: TestClient, headers: dict[str, str], test_engine: Engine
) -> None:
    question = {"content": "What is WHERE?", "topic_id": 1, "action": "explain"}
    client.post("/api/sessions/1/items/next", headers=headers, json={"topic_id": 1})

    # The task is open and has no attempt, so this explain turns into a hint.
    client.post("/api/sessions/1/messages", headers=headers, json=question)
    assert client.post("/api/sessions/1/next", headers=headers).json()["action"] == (
        "learn"
    )

    with Session(test_engine) as db:
        db.get_one(StudySession, 1).state = {"pending_item_id": None}
        db.commit()
    client.post("/api/sessions/1/messages", headers=headers, json=question)

    with Session(test_engine) as db:
        assert db.get_one(StudySession, 1).state["explained_topic_ids"] == [1]
    assert client.post("/api/sessions/1/next", headers=headers).json()["action"] == (
        "practice"
    )


def test_study_cycle_changes_mastery(
    client: TestClient, headers: dict[str, str], test_engine: Engine
) -> None:
    first = client.post("/api/sessions/1/next", headers=headers).json()
    item = client.post(
        "/api/sessions/1/items/next", headers=headers, json={"topic_id": 1}
    ).json()
    attempt = client.post(
        "/api/sessions/1/attempts",
        headers=headers,
        json={"item_id": item["id"], "answer": RIGHT},
    ).json()
    second = client.post("/api/sessions/1/next", headers=headers).json()

    assert first["action"] == "learn"
    assert attempt["mastery"]["p_before"] == first["p_known"]
    assert attempt["mastery"]["p_after"] > first["p_known"]
    assert attempt["next"] == second
    assert second["action"] == "practice"
    assert second["p_known"] == attempt["mastery"]["p_after"]
    with Session(test_engine) as db:
        traces = db.scalars(select(AgentTrace).order_by(AgentTrace.id)).all()
    assert [(t.agent, t.input["action"]) for t in traces] == [
        ("mentor", "plan"),
        ("examiner", "next_item"),
        ("examiner", "grade"),
        ("mentor", "update"),
        ("mentor", "plan"),
        ("mentor", "plan"),
    ]
    assert all(t.model is None for t in traces)
    assert all("secret key" not in str(t.input) + str(t.output) for t in traces)


def teacher_trace(engine: Engine) -> AgentTrace:
    with Session(engine) as db:
        return db.scalars(select(AgentTrace).where(AgentTrace.agent == "teacher")).one()


def test_review_error_gets_diagnosis_but_not_answer_key(
    client: TestClient,
    headers: dict[str, str],
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list] = []

    def generate(model: str, system: str, messages: list) -> tuple[str, int, int]:
        calls.append([system, messages])
        return "Your WHERE keeps too many rows.\nSOURCES: 1", 10, 5

    monkeypatch.setattr(fake, "generate", generate)
    client.post("/api/sessions/1/items/next", headers=headers, json={"topic_id": 1})
    attempt = client.post(
        "/api/sessions/1/attempts",
        headers=headers,
        json={"item_id": 1, "answer": WRONG},
    ).json()

    response = client.post(
        "/api/sessions/1/messages",
        headers=headers,
        json={"content": "Review my mistake", "action": "review_error"},
    )

    assert attempt["misconception_tags"] == ["extra_rows"]
    assert response.status_code == 201
    assert response.json()["content"] == "Your WHERE keeps too many rows."
    trace = teacher_trace(test_engine)
    assert trace.input["mode"] == "review_error"
    assert trace.input["task_prompt"] == "Rich employees"
    assert trace.input["student_query"] == WRONG
    assert trace.input["misconception_tags"] == ["extra_rows"]
    assert "secret key" not in json.dumps(trace.input)
    assert "secret key" not in json.dumps(calls)
    assert "Mode: review_error" in calls[0][0]
    with Session(test_engine) as db:
        saved = db.scalars(select(Attempt)).one()
        assert saved.misconception_tags == ["extra_rows"]
        assert "secret key" not in json.dumps(db.get_one(StudySession, 1).state)
        assert db.scalar(select(UsageDaily.messages_count)) == 1


def test_review_error_without_wrong_attempt_is_409(
    client: TestClient, headers: dict[str, str], test_engine: Engine
) -> None:
    review = {"content": "Review my mistake", "action": "review_error"}
    url = "/api/sessions/1/messages"

    no_attempt = client.post(url, headers=headers, json=review)
    client.post("/api/sessions/1/items/next", headers=headers, json={"topic_id": 1})
    client.post(
        "/api/sessions/1/attempts",
        headers=headers,
        json={"item_id": 1, "answer": RIGHT},
    )
    after_right = client.post(url, headers=headers, json=review)

    assert no_attempt.status_code == after_right.status_code == 409
    assert after_right.json() == {"detail": "no_error_to_review"}
    with Session(test_engine) as db:
        assert db.scalar(select(func.count()).select_from(UsageDaily)) == 0
        assert db.scalar(select(func.count()).select_from(Message)) == 0


@pytest.mark.usefixtures("headers")
def test_open_new_task_does_not_turn_review_into_hint(test_engine: Engine) -> None:
    # The task with the error is reviewed even though a task without an attempt is open.
    state = turn_state(
        event="message",
        user_message="Review my mistake",
        history=[],
        action="review_error",
        pending_item_id=1,
        last_grade={
            "attempt_id": 1,
            "item_id": 1,
            "topic_id": 1,
            "correct": False,
            "feedback_code": "sql_error",
            "tags": ["sql_error"],
            "answer": "SELECT nme FROM employees",
            "error": "no such column: nme",
        },
    )
    with Session(test_engine) as db:
        turn_graph.invoke(
            state, {"recursion_limit": MAX_STEPS}, context=TurnContext(db)
        )
        db.commit()

    trace = teacher_trace(test_engine)
    assert trace.input["mode"] == "review_error"
    assert trace.input["sql_error"] == "no such column: nme"


def test_task_open_in_other_session_turns_explain_into_hint(
    client: TestClient, headers: dict[str, str], test_engine: Engine
) -> None:
    client.post("/api/sessions/1/items/next", headers=headers, json={"topic_id": 1})
    client.post("/api/sessions", headers=headers, json={"course_id": 1})

    # A new session must not be a way to get the solution before trying the task.
    response = client.post(
        "/api/sessions/2/messages",
        headers=headers,
        json={"content": "Write the query: Rich employees", "action": "explain"},
    )

    assert response.status_code == 201
    trace = teacher_trace(test_engine)
    assert trace.session_id == 2
    assert trace.input["mode"] == "hint"
    assert trace.input["task_prompt"] == "Rich employees"


def test_hint_uses_topic_of_open_task(
    client: TestClient, headers: dict[str, str], test_engine: Engine
) -> None:
    client.post("/api/sessions/1/items/next", headers=headers, json={"topic_id": 1})

    # The student picked another topic in the chat while the WHERE task is open.
    client.post(
        "/api/sessions/1/messages",
        headers=headers,
        json={"content": "How to sort?", "topic_id": 2},
    )

    trace = teacher_trace(test_engine)
    assert trace.input["mode"] == "hint"
    assert trace.input["topic_title"] == "WHERE"
    assert trace.input["task_prompt"] == "Rich employees"


def test_new_task_closes_tasks_of_other_sessions(
    client: TestClient, headers: dict[str, str], test_engine: Engine
) -> None:
    client.post("/api/sessions/1/items/next", headers=headers, json={"topic_id": 1})
    client.post("/api/sessions", headers=headers, json={"course_id": 1})
    client.post("/api/sessions/2/items/next", headers=headers, json={"topic_id": 1})

    old = client.post(
        "/api/sessions/1/attempts",
        headers=headers,
        json={"item_id": 1, "answer": RIGHT},
    )

    assert old.status_code == 409
    assert old.json() == {"detail": "item_not_open"}
    with Session(test_engine) as db:
        assert db.get_one(StudySession, 1).state.get("pending_item_id") is None
        assert db.get_one(StudySession, 2).state["pending_item_id"] == 1


def test_teacher_gets_the_mastery_of_the_topic(
    client: TestClient,
    headers: dict[str, str],
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contents: list[str] = []

    def generate(model: str, system: str, messages: list) -> tuple[str, int, int]:
        contents.append(messages[-1]["content"])
        return "WHERE filters rows.\nSOURCES: 1", 10, 5

    monkeypatch.setattr(fake, "generate", generate)
    client.post(
        "/api/sessions/1/messages",
        headers=headers,
        json={"content": "What is WHERE?", "topic_id": 1, "action": "explain"},
    )

    prior = client.post("/api/sessions/1/next", headers=headers).json()["p_known"]
    assert teacher_trace(test_engine).input["p_known"] == prior
    assert f"Mastery: {prior:.2f}" in contents[0]


def test_sql_queries_are_found_in_blocks_and_inline_code() -> None:
    text = (
        "Use `WHERE`, for example `SELECT name FROM t`.\n"
        "```sql\n-- rich ones\nSELECT a FROM t;\n"
        "WITH x AS (SELECT 1) SELECT * FROM x;\n```"
    )

    assert sql_queries(text) == [
        "SELECT a FROM t",
        "WITH x AS (SELECT 1) SELECT * FROM x",
        "SELECT name FROM t",
    ]
    assert without_queries(text) == "Use `WHERE`, for example ."


def teacher_traces(engine: Engine) -> list[AgentTrace]:
    with Session(engine) as db:
        query = select(AgentTrace).where(AgentTrace.agent == "teacher")
        return list(db.scalars(query.order_by(AgentTrace.id)))


def reply_in_turn(monkeypatch: pytest.MonkeyPatch, replies: list[str]) -> list[list]:
    calls: list[list] = []

    def generate(model: str, system: str, messages: list) -> tuple[str, int, int]:
        calls.append([system, messages])
        return replies[len(calls) - 1], 10, 5

    monkeypatch.setattr(fake, "generate", generate)
    return calls


SOLUTION = f"Like this:\n```sql\n{RIGHT};\n```\nSOURCES: 1"
OTHER_EXAMPLE = (
    "For example:\n```sql\nSELECT name FROM employees WHERE salary < 350\n```"
)


def test_reply_that_solves_an_unsolved_task_is_written_again(
    client: TestClient,
    headers: dict[str, str],
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = reply_in_turn(monkeypatch, [SOLUTION, OTHER_EXAMPLE])

    # No task is open, yet the question is the task: its query gives the key's result.
    response = client.post(
        "/api/sessions/1/messages",
        headers=headers,
        json={"content": "Who earns more than 350?", "topic_id": 1},
    )

    assert response.json()["content"] == OTHER_EXAMPLE
    first, second = teacher_traces(test_engine)
    assert first.output["blocked_item_id"] == 1
    assert second.input["mode"] == "explain"
    assert second.input["blocked_query"] == RIGHT
    assert second.output["blocked_item_id"] is None
    assert f"<blocked_query>\n{RIGHT}\n</blocked_query>" in calls[1][1][-1]["content"]
    assert "secret key" not in json.dumps(calls)


def test_answer_of_a_solved_task_is_not_blocked(
    client: TestClient,
    headers: dict[str, str],
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client.post("/api/sessions/1/items/next", headers=headers, json={"topic_id": 1})
    client.post(
        "/api/sessions/1/attempts",
        headers=headers,
        json={"item_id": 1, "answer": RIGHT},
    )
    reply_in_turn(monkeypatch, [SOLUTION])

    response = client.post(
        "/api/sessions/1/messages",
        headers=headers,
        json={"content": "Show the query again", "topic_id": 1},
    )

    assert RIGHT in response.json()["content"]
    (trace,) = teacher_traces(test_engine)
    assert trace.output["blocked_item_id"] is None


def test_reply_that_still_solves_the_task_loses_its_queries(
    client: TestClient,
    headers: dict[str, str],
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reply_in_turn(monkeypatch, [SOLUTION, SOLUTION])

    response = client.post(
        "/api/sessions/1/messages",
        headers=headers,
        json={"content": "Who earns more than 350?", "topic_id": 1},
    )

    assert response.json()["content"] == "Like this:"
    assert [t.output["blocked_item_id"] for t in teacher_traces(test_engine)] == [1, 1]


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def test_agents_are_called_only_by_orchestrator() -> None:
    # Agents never call each other; only the orchestrator calls them.
    for path in APP_DIR.rglob("*.py"):
        package = path.relative_to(APP_DIR).parts[0]
        agent_imports = {
            module
            for module in imported_modules(path)
            if module == "app.agents" or module.startswith("app.agents.")
        }
        if package == "agents":
            assert not agent_imports, f"{path.name} imports another agent"
        elif package != "orchestrator":
            assert not agent_imports, f"{path} calls an agent past the orchestrator"
