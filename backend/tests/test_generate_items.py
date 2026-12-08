import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.llm import fake
from app.models import AgentTrace, Course, Item, Topic
from app.users import create_user

ADMIN_EMAIL = "admin@example.com"
STUDENT = {
    "email": "student@example.com",
    "password": "secret123",
    "name": "Aliya",
    "language": "ru",
}
PASSWORD = "secret123"
FIXTURE = """
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, salary INTEGER);
INSERT INTO employees VALUES (1, 'Aliya', 300), (2, 'Bolat', 500), (3, 'Dana', 400);
"""
RICH = {
    "prompt": "Выведите имена сотрудников с зарплатой больше 350.",
    "answer_key": "SELECT name FROM employees WHERE salary > 350",
    "difficulty": 2,
    "ordered": False,
}
BY_SALARY = {
    "prompt": "Выведите имена сотрудников по убыванию зарплаты.",
    "answer_key": "SELECT name FROM employees\nORDER  BY salary DESC",
    "difficulty": 1,
    "ordered": True,
}
BROKEN = {**RICH, "prompt": "Broken key", "answer_key": "SELECT nme FROM employees"}
NO_ROWS = {
    **RICH,
    "prompt": "Nobody earns that much",
    "answer_key": "SELECT name FROM employees WHERE salary > 1000",
}
NO_ORDER_BY = {**BY_SALARY, "prompt": "Unsorted", "answer_key": RICH["answer_key"]}
WRITES = {**RICH, "prompt": "Deletes rows", "answer_key": "DELETE FROM employees"}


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
        db.add(Course(title="SQL", language="ru"))
        db.flush()
        db.add_all(
            [
                Topic(course_id=1, title="SELECT и WHERE", position=1),
                Topic(course_id=1, title="Empty", position=2),
            ]
        )
        db.flush()
        db.add_all(
            [
                bank_item("Bank task 1", difficulty=1),
                bank_item("Bank task 2", difficulty=1),
                bank_item("Bank task 3", difficulty=2),
                # The topic teaches sorting too, so generated sort tasks fit it.
                bank_item("Bank task 4", difficulty=3, ordered=True),
            ]
        )
        db.commit()


def bank_item(prompt: str, difficulty: int, ordered: bool = False) -> Item:
    key = "SELECT name FROM employees"
    return Item(
        topic_id=1,
        type="sql_query",
        prompt=prompt,
        answer_key=f"{key} ORDER BY salary" if ordered else key,
        fixture=FIXTURE,
        difficulty=difficulty,
        ordered=ordered,
        source="bank",
    )


def use_replies(monkeypatch: pytest.MonkeyPatch, replies: list[str]) -> list[dict]:
    calls: list[dict] = []

    def generate(model: str, system: str, messages: list) -> tuple[str, int, int]:
        calls.append({"model": model, "system": system, "messages": list(messages)})
        return replies[len(calls) - 1], 100, 50

    monkeypatch.setattr(fake, "generate", generate)
    return calls


def as_reply(*items: dict) -> str:
    return json.dumps(list(items), ensure_ascii=False)


def generate(
    client: TestClient, headers: dict[str, str], count: int = 2, topic_id: int = 1
) -> dict:
    response = client.post(
        f"/api/admin/topics/{topic_id}/items/generate",
        headers=headers,
        json={"count": count, "difficulty": 2},
    )
    return {"status": response.status_code, "body": response.json()}


def generation_traces(test_engine: Engine) -> list[AgentTrace]:
    with Session(test_engine) as db:
        return list(db.scalars(select(AgentTrace).order_by(AgentTrace.id)))


def test_generated_items_are_saved_with_trace(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Models often wrap JSON in a Markdown code block.
    calls = use_replies(monkeypatch, [f"```json\n{as_reply(RICH, BY_SALARY)}\n```"])

    result = generate(client, admin)

    assert result["status"] == 201
    assert result["body"] == {
        "created": [
            {
                "id": 5,
                "topic_id": 1,
                "type": "sql_query",
                "prompt": RICH["prompt"],
                "answer_key": RICH["answer_key"],
                "difficulty": 2,
                "ordered": False,
                "source": "generated",
            },
            {
                "id": 6,
                "topic_id": 1,
                "type": "sql_query",
                "prompt": BY_SALARY["prompt"],
                "answer_key": BY_SALARY["answer_key"],
                # The admin asked for difficulty 2; the model's 1 is not used.
                "difficulty": 2,
                "ordered": True,
                "source": "generated",
            },
        ],
        "rejected": 0,
    }
    with Session(test_engine) as db:
        saved = db.get(Item, 5)
        assert saved is not None
        assert saved.fixture == FIXTURE

    assert len(calls) == 1
    assert calls[0]["model"] == settings.examiner_model
    assert "SQLite" in calls[0]["system"]
    request = calls[0]["messages"][0]["content"]
    assert "<topic>SELECT и WHERE</topic>" in request
    assert "INSERT INTO employees" in request
    examples, existing = request.split("<existing>")
    assert "Bank task 3" in examples
    # Three examples at most, the asked difficulty first; the others are listed
    # only by their text, so the model does not repeat them.
    assert "Bank task 4" not in examples
    assert "Bank task 4" in existing

    [trace] = generation_traces(test_engine)
    assert trace.agent == "examiner"
    assert trace.session_id is None
    assert trace.model == settings.examiner_model
    assert (trace.tokens_in, trace.tokens_out) == (100, 50)
    assert trace.input["action"] == "generate_items"
    assert trace.input["example_item_ids"] == [3, 1, 2]
    assert trace.output["llm_calls"] == 1
    assert [row["item_id"] for row in trace.output["items"]] == [5, 6]


def test_extra_items_are_dropped(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_replies(monkeypatch, [as_reply(RICH, BY_SALARY)])

    result = generate(client, admin, count=1)

    assert [item["prompt"] for item in result["body"]["created"]] == [RICH["prompt"]]
    assert result["body"]["rejected"] == 0


def test_invalid_json_is_retried(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = use_replies(
        monkeypatch,
        ["Here are your tasks!", '[{"prompt": "No key"}]', as_reply(RICH)],
    )

    result = generate(client, admin, count=1)

    assert result["status"] == 201
    assert len(result["body"]["created"]) == 1
    assert len(calls) == 3
    retry = calls[1]["messages"]
    assert retry[1] == {"role": "assistant", "content": "Here are your tasks!"}
    assert retry[2]["content"].startswith("Your reply is not valid")
    assert "answer_key" in calls[2]["messages"][-1]["content"]

    [trace] = generation_traces(test_engine)
    assert trace.output["llm_calls"] == 3
    assert (trace.tokens_in, trace.tokens_out) == (300, 150)


def test_invalid_json_three_times_is_llm_error(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = use_replies(monkeypatch, ["not json", "[]", "{}"])

    result = generate(client, admin)

    assert result == {"status": 503, "body": {"detail": "llm_unavailable"}}
    assert len(calls) == 3
    with Session(test_engine) as db:
        assert db.scalars(select(Item).where(Item.source == "generated")).all() == []
    assert generation_traces(test_engine) == []


def test_items_failing_the_check_are_rejected(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_replies(monkeypatch, [as_reply(BROKEN, NO_ROWS, NO_ORDER_BY, WRITES, RICH)])

    result = generate(client, admin, count=5)

    assert result["status"] == 201
    assert [item["prompt"] for item in result["body"]["created"]] == [RICH["prompt"]]
    assert result["body"]["rejected"] == 4
    with Session(test_engine) as db:
        generated = db.scalars(select(Item).where(Item.source == "generated")).all()
        assert [item.prompt for item in generated] == [RICH["prompt"]]

    [trace] = generation_traces(test_engine)
    reasons = [row["rejected"] for row in trace.output["items"]]
    assert reasons[0].startswith("sql_error: no such column")
    assert reasons[1:3] == ["no_rows", "ordered_without_order_by"]
    assert reasons[3] == "sql_error: only SELECT and WITH queries are allowed"
    assert reasons[4] is None


def test_item_with_result_of_existing_one_is_rejected(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Other words, but the bank items' answer would be right for it too.
    like_bank = {
        **RICH,
        "prompt": "Show every employee",
        "answer_key": "SELECT name FROM employees WHERE salary > 0",
    }
    like_rich = {**RICH, "prompt": "Who earns more than 350?"}
    use_replies(monkeypatch, [as_reply(like_bank, RICH, like_rich)])

    result = generate(client, admin, count=3)

    assert [item["prompt"] for item in result["body"]["created"]] == [RICH["prompt"]]
    [trace] = generation_traces(test_engine)
    reasons = [row["rejected"] for row in trace.output["items"]]
    assert reasons == ["same_result", None, "same_result"]


def test_sort_task_in_topic_without_sorting_is_rejected(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    test_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with Session(test_engine) as db:
        db.get_one(Item, 4).ordered = False
        db.commit()
    use_replies(monkeypatch, [as_reply(BY_SALARY, RICH)])

    result = generate(client, admin)

    assert [item["prompt"] for item in result["body"]["created"]] == [RICH["prompt"]]
    [trace] = generation_traces(test_engine)
    reasons = [row["rejected"] for row in trace.output["items"]]
    assert reasons == ["ordered_not_in_topic", None]


def test_student_cannot_generate(
    client: TestClient, course: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = use_replies(monkeypatch, [as_reply(RICH)])
    client.post("/api/auth/register", json=STUDENT)
    credentials = {"email": STUDENT["email"], "password": STUDENT["password"]}
    tokens = client.post("/api/auth/login", json=credentials).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    result = generate(client, headers)

    assert result == {"status": 403, "body": {"detail": "admin_required"}}
    assert calls == []


def test_topic_without_bank_items_and_missing_topic(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = use_replies(monkeypatch, [as_reply(RICH)])

    assert generate(client, admin, topic_id=2) == {
        "status": 404,
        "body": {"detail": "no_items"},
    }
    assert generate(client, admin, topic_id=99) == {
        "status": 404,
        "body": {"detail": "topic_not_found"},
    }
    assert generate(client, admin, count=6)["status"] == 422
    assert calls == []


def test_generation_trace_is_listed_without_session(
    client: TestClient,
    admin: dict[str, str],
    course: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_replies(monkeypatch, [as_reply(RICH)])
    generate(client, admin, count=1)

    response = client.get("/api/admin/traces", headers=admin)

    [row] = response.json()
    assert response.status_code == 200
    assert row["agent"] == "examiner"
    assert row["session_id"] is None
    assert row["user_email"] is None
