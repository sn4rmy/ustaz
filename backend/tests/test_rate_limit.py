from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import settings
from app.ratelimit import WINDOW_SECONDS, seconds_to_wait
from app.scripts.seed import add_items, create_course

STUDENT = {
    "email": "student@example.com",
    "password": "secret123",
    "name": "Aliya",
    "language": "ru",
}
OTHER_STUDENT = {**STUDENT, "email": "other@example.com"}


@pytest.fixture(autouse=True)
def materials_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "materials_dir", str(tmp_path))


@pytest.fixture
def course(client: TestClient, test_engine: Engine) -> None:
    with Session(test_engine) as db:
        course = create_course(db)
        add_items(db, course.id)
        db.commit()


def login(client: TestClient, user: dict[str, str]) -> Response:
    credentials = {"email": user["email"], "password": user["password"]}
    return client.post("/api/auth/login", json=credentials)


def student_headers(client: TestClient, user: dict[str, str]) -> dict[str, str]:
    client.post("/api/auth/register", json=user)
    tokens = login(client, user).json()
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def assert_too_many_requests(response: Response) -> None:
    assert response.status_code == 429
    assert response.json() == {"detail": "too_many_requests"}
    assert 1 <= int(response.headers["Retry-After"]) <= WINDOW_SECONDS


def test_requests_over_the_limit_wait_for_the_window() -> None:
    assert [seconds_to_wait("key", 3, now) for now in (100, 101, 102)] == [0, 0, 0]

    assert seconds_to_wait("key", 3, 110) == 50
    # At 160 the request made at 100 has left the window.
    assert seconds_to_wait("key", 3, 160) == 0


def test_keys_are_counted_separately() -> None:
    assert seconds_to_wait("auth:1.2.3.4", 1, 100) == 0
    assert seconds_to_wait("auth:5.6.7.8", 1, 100) == 0
    assert seconds_to_wait("auth:1.2.3.4", 1, 100) > 0


def test_sign_in_requests_share_one_limit_per_ip(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_auth_per_minute", 3)

    register = client.post("/api/auth/register", json=STUDENT)
    tokens = login(client, STUDENT).json()
    third = login(client, STUDENT)
    fourth = login(client, STUDENT)
    # Refresh is not counted and works over the limit.
    refresh = client.post(
        "/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )

    assert register.status_code == 201
    assert third.status_code == 200
    assert_too_many_requests(fourth)
    assert refresh.status_code == 200


def test_password_guessing_is_stopped(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_auth_per_minute", 3)
    guesses = [{**STUDENT, "password": f"guess-{n}"} for n in range(3)]

    responses = [login(client, guess) for guess in guesses]
    right_password = login(client, STUDENT)

    assert [response.status_code for response in responses] == [401, 401, 401]
    # Even the right password waits: the limit counts every try from the address.
    assert_too_many_requests(right_password)


@pytest.mark.usefixtures("course")
def test_study_requests_are_limited_per_user(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    student = student_headers(client, STUDENT)
    other = student_headers(client, OTHER_STUDENT)
    for headers in (student, other):
        client.post("/api/sessions", headers=headers, json={"course_id": 1})
    monkeypatch.setattr(settings, "rate_limit_study_per_minute", 3)

    message = client.post(
        "/api/sessions/1/messages", headers=student, json={"content": "WHERE?"}
    )
    item = client.post(
        "/api/sessions/1/items/next", headers=student, json={"topic_id": 1}
    )
    attempt = client.post(
        "/api/sessions/1/attempts",
        headers=student,
        json={"item_id": item.json()["id"], "answer": "SELECT 1"},
    )
    fourth = client.post(
        "/api/sessions/1/items/next", headers=student, json={"topic_id": 1}
    )
    other_student = client.post(
        "/api/sessions/2/items/next", headers=other, json={"topic_id": 1}
    )
    # The Mentor's step has no LLM call, but it changes the session, so it counts too.
    mentor = client.post("/api/sessions/1/next", headers=student)
    progress = client.get("/api/progress?course_id=1", headers=student)

    assert [message.status_code, item.status_code, attempt.status_code] == [
        201,
        200,
        201,
    ]
    assert_too_many_requests(fourth)
    assert_too_many_requests(mentor)
    assert other_student.status_code == 200
    # Reading is not limited.
    assert progress.status_code == 200


@pytest.mark.usefixtures("course")
def test_missing_token_is_checked_before_the_limit(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_study_per_minute", 0)

    response = client.post("/api/sessions/1/items/next", json={"topic_id": 1})

    assert response.status_code == 401
    assert response.json() == {"detail": "not_authenticated"}
