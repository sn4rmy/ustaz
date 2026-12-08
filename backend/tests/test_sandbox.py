import re

import pytest

from app.orchestrator.answer_check import run_or_none, sql_queries
from app.sandbox import QueryResult, SandboxError, compare, describe, run_query, sqlite
from app.scripts.seed import FIXTURE_PATH, MATERIALS_DIR, TOPICS, load_items

FIXTURE = """
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, salary INTEGER);
INSERT INTO employees VALUES (1, 'Aliya', 300), (2, 'Bolat', 500), (3, 'Dana', 400);
"""


def grade_like(query: str, reference: str, ordered: bool = False) -> bool:
    return compare(run_query(FIXTURE, query), run_query(FIXTURE, reference), ordered)


def test_select_returns_columns_and_rows() -> None:
    result = run_query(FIXTURE, "SELECT name, salary FROM employees WHERE salary > 350")

    assert result.columns == ["name", "salary"]
    assert result.rows == [("Bolat", 500), ("Dana", 400)]


def test_right_and_wrong_query() -> None:
    reference = "SELECT name FROM employees WHERE salary > 350"

    assert grade_like("SELECT name FROM employees WHERE salary >= 400", reference)
    assert not grade_like("SELECT name FROM employees", reference)


def test_other_query_with_same_result_is_right() -> None:
    reference = "SELECT COUNT(*) FROM employees"

    assert grade_like("SELECT COUNT(id) AS total FROM employees", reference)
    assert grade_like(
        "WITH e AS (SELECT * FROM employees) SELECT COUNT(*) FROM e", reference
    )


def test_number_of_columns_matters() -> None:
    reference = "SELECT name FROM employees"

    assert not grade_like("SELECT name, salary FROM employees", reference)


@pytest.mark.parametrize(
    "query",
    [
        "INSERT INTO employees VALUES (4, 'Erlan', 100)",
        "UPDATE employees SET salary = 0",
        "DELETE FROM employees",
        "DROP TABLE employees",
        "ATTACH DATABASE ':memory:' AS other",
        "PRAGMA table_info(employees)",
        "CREATE TABLE other (id INTEGER)",
        "WITH e AS (SELECT id FROM employees) DELETE FROM employees",
    ],
)
def test_writes_and_settings_are_blocked(query: str) -> None:
    with pytest.raises(SandboxError, match="only SELECT and WITH"):
        run_query(FIXTURE, query)


def test_second_statement_is_not_run() -> None:
    with pytest.raises(SandboxError):
        run_query(FIXTURE, "SELECT 1; DROP TABLE employees")


def test_endless_recursive_query_is_stopped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sqlite, "TIME_LIMIT_SECONDS", 0.2)
    query = (
        "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n) "
        "SELECT COUNT(*) FROM n"
    )

    with pytest.raises(SandboxError, match="longer than 0.2 seconds"):
        run_query(FIXTURE, query)


def test_too_many_rows_is_an_error() -> None:
    query = (
        "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM n LIMIT 5000) "
        "SELECT x FROM n"
    )

    with pytest.raises(SandboxError, match="more than 1000 rows"):
        run_query(FIXTURE, query)


def test_huge_value_is_an_error() -> None:
    with pytest.raises(SandboxError):
        run_query(FIXTURE, "SELECT zeroblob(10000000)")


def test_syntax_error_has_sqlite_text() -> None:
    with pytest.raises(SandboxError, match="no such table: staff"):
        run_query(FIXTURE, "SELECT * FROM staff")


def test_order_counts_only_when_ordered() -> None:
    reference = "SELECT name FROM employees ORDER BY salary DESC"
    other_order = "SELECT name FROM employees ORDER BY salary"

    assert grade_like(other_order, reference, ordered=False)
    assert not grade_like(other_order, reference, ordered=True)
    assert grade_like("SELECT name FROM employees ORDER BY 0 - salary", reference, True)


def test_duplicate_rows_are_counted() -> None:
    student = QueryResult(["x"], [(1,), (1,), (2,)])
    reference = QueryResult(["x"], [(1,), (2,), (2,)])

    assert not compare(student, reference, ordered=False)


def test_floats_are_compared_rounded() -> None:
    student = QueryResult(["avg"], [(0.1 + 0.2,)])
    reference = QueryResult(["avg"], [(0.3,)])

    assert compare(student, reference, ordered=False)


def test_describe_lists_tables_and_columns() -> None:
    assert describe(FIXTURE) == [
        {
            "table": "employees",
            "columns": ["id INTEGER", "name TEXT", "salary INTEGER"],
        }
    ]


def test_seed_has_enough_runnable_items_per_topic() -> None:
    fixture = FIXTURE_PATH.read_text(encoding="utf-8")
    items = load_items()

    assert list(items) == TOPICS
    for topic_items in items.values():
        # After one wrong answer BKT needs about five right ones to reach mastery.
        assert 8 <= len(topic_items) <= 10
        assert {item["difficulty"] for item in topic_items} == {1, 2, 3}
        prompts = [item["prompt"] for item in topic_items]
        assert len(set(prompts)) == len(prompts)
        for item in topic_items:
            result = run_query(fixture, item["answer_key"])
            assert result.rows, item["answer_key"]
            has_order_by = re.search(r"\bORDER BY\b", item["answer_key"]) is not None
            assert item["ordered"] == has_order_by, item["answer_key"]


def test_seed_materials_do_not_contain_answer_keys() -> None:
    # The Teacher answers from the materials, so a solution written there would be
    # given to the student before the attempt.
    def words(text: str) -> str:
        return " ".join(text.lower().replace(";", " ").split())

    materials = {
        path.name: words(path.read_text(encoding="utf-8"))
        for path in MATERIALS_DIR.glob("*.md")
    }
    for topic_items in load_items().values():
        for item in topic_items:
            for name, text in materials.items():
                assert words(item["answer_key"]) not in text, (name, item["prompt"])


def test_seed_examples_do_not_give_the_result_of_an_answer_key() -> None:
    # Another query with the key's result is a solution too, and the Teacher's reply
    # with one would be replaced by a hint (orchestrator/answer_check.py).
    fixture = FIXTURE_PATH.read_text(encoding="utf-8")
    keys = [
        (item, run_query(fixture, item["answer_key"]))
        for topic_items in load_items().values()
        for item in topic_items
    ]
    for path in MATERIALS_DIR.glob("*.md"):
        for query in sql_queries(path.read_text(encoding="utf-8")):
            result = run_or_none(fixture, query)
            if result is None:
                continue
            for item, key in keys:
                assert not compare(result, key, item["ordered"]), (
                    path.name,
                    query,
                    item["prompt"],
                )
