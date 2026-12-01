import json
from collections.abc import Iterator
from dataclasses import asdict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.models import Course, Mastery, Topic, User
from app.scripts.seed import update_bkt_params
from app.student_model import (
    BktParams,
    default_params,
    params_for,
    update,
    update_mastery,
)
from app.student_model.bkt import DEFAULT_PARAMS_PATH

PARAMS = BktParams(prior=0.3, learn=0.1, guess=0.2, slip=0.1)


def test_correct_answer() -> None:
    # Knows and answers: 0.3 * 0.9 = 0.27; guesses: 0.7 * 0.2 = 0.14.
    # After the answer 0.27 / 0.41 = 0.65854, then learns: + 0.34146 * 0.1.
    assert update(0.3, True, PARAMS) == pytest.approx(0.69268, abs=1e-5)


def test_wrong_answer() -> None:
    # Knows but slips: 0.3 * 0.1 = 0.03; does not know: 0.7 * 0.8 = 0.56.
    # After the answer 0.03 / 0.59 = 0.05085, then learns: + 0.94915 * 0.1.
    assert update(0.3, False, PARAMS) == pytest.approx(0.14576, abs=1e-5)


def test_series_of_correct_answers_reaches_mastery() -> None:
    p_known = PARAMS.prior
    for _ in range(4):
        p_next = update(p_known, True, PARAMS)
        assert p_next > p_known
        p_known = p_next

    assert p_known > 0.95


def test_default_params_come_from_seed_file() -> None:
    data = json.loads(DEFAULT_PARAMS_PATH.read_text(encoding="utf-8"))

    params = default_params()

    assert params == BktParams(**data)
    for value in (params.prior, params.learn, params.guess, params.slip):
        assert 0 < value < 1


def test_params_for_topic() -> None:
    with_params = Topic(title="JOIN", position=1, bkt_params=asdict(PARAMS))
    without_params = Topic(title="JOIN", position=1, bkt_params=None)

    assert params_for(with_params) == PARAMS
    assert params_for(without_params) == default_params()


@pytest.fixture
def db(client: TestClient, test_engine: Engine) -> Iterator[Session]:
    # The client fixture truncates the tables after the test.
    with Session(test_engine) as db:
        db.add(User(email="s@example.com", password_hash="x", name="S", language="ru"))
        db.add(Course(title="SQL", language="ru"))
        db.flush()
        db.add_all(
            [
                Topic(
                    course_id=1, title="WHERE", position=1, bkt_params=asdict(PARAMS)
                ),
                Topic(course_id=1, title="JOIN", position=2, bkt_params=None),
            ]
        )
        db.commit()
        yield db


def test_first_attempt_starts_from_prior(db: Session) -> None:
    p_before, p_after = update_mastery(db, user_id=1, topic_id=1, correct=True)

    assert p_before == pytest.approx(0.3)
    assert p_after == pytest.approx(0.69268, abs=1e-5)
    mastery = db.get_one(Mastery, (1, 1))
    assert mastery.p_known == p_after
    assert mastery.attempts_count == 1


def test_next_attempt_continues_from_saved_value(db: Session) -> None:
    _, p_first = update_mastery(db, user_id=1, topic_id=1, correct=True)
    db.commit()

    p_before, p_after = update_mastery(db, user_id=1, topic_id=1, correct=False)

    assert p_before == p_first
    assert p_after == pytest.approx(update(p_first, False, PARAMS))
    assert db.get_one(Mastery, (1, 1)).attempts_count == 2


def test_topic_without_params_uses_defaults(db: Session) -> None:
    defaults = default_params()

    p_before, p_after = update_mastery(db, user_id=1, topic_id=2, correct=True)

    assert p_before == pytest.approx(defaults.prior)
    assert p_after == pytest.approx(update(defaults.prior, True, defaults))


def test_seed_overwrites_topic_params(db: Session) -> None:
    assert update_bkt_params(db, course_id=1) == 2
    db.commit()

    for topic_id in (1, 2):
        assert db.get_one(Topic, topic_id).bkt_params == asdict(default_params())
