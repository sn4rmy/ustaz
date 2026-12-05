import pytest

from app.agents.examiner import diagnose
from app.sandbox import SandboxError, run_query

FIXTURE = """
CREATE TABLE departments (id INTEGER PRIMARY KEY, name TEXT);
INSERT INTO departments VALUES (1, 'Sales'), (2, 'IT'), (3, 'HR');
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, salary INTEGER,
                        department_id INTEGER);
INSERT INTO employees VALUES
    (1, 'Aliya', 300, 1), (2, 'Bolat', 500, 2), (3, 'Dana', 400, 2),
    (4, 'Erlan', 200, NULL);
"""
# Every employee with a department name, also those without a department.
LEFT_JOIN = (
    "SELECT e.name, d.name FROM employees e "
    "LEFT JOIN departments d ON d.id = e.department_id"
)


def tags_for(student: str, reference: str, ordered: bool = False) -> list[str]:
    try:
        result = run_query(FIXTURE, student)
    except SandboxError as error:
        return diagnose(error, run_query(FIXTURE, reference), ordered)
    return diagnose(result, run_query(FIXTURE, reference), ordered)


def test_right_answer_has_no_tags() -> None:
    other_text = LEFT_JOIN.replace("e.name, d.name", "e.name AS who, d.name AS dept")

    assert tags_for(other_text, LEFT_JOIN) == []


def test_sql_error() -> None:
    assert tags_for("SELECT name FROM staff", LEFT_JOIN) == ["sql_error"]


@pytest.mark.parametrize(
    "student",
    [
        "SELECT e.name FROM employees e",
        "SELECT d.name, e.name FROM employees e "
        "LEFT JOIN departments d ON d.id = e.department_id",
    ],
    ids=["other_number", "swapped"],
)
def test_wrong_columns(student: str) -> None:
    assert tags_for(student, LEFT_JOIN) == ["wrong_columns"]


def test_inner_join_instead_of_left_misses_rows() -> None:
    inner = LEFT_JOIN.replace("LEFT JOIN", "JOIN")

    assert tags_for(inner, LEFT_JOIN) == ["missing_rows"]


def test_extra_rows() -> None:
    reference = "SELECT name FROM employees WHERE salary >= 400"
    student = "SELECT name FROM employees WHERE salary >= 300"

    assert tags_for(student, reference) == ["extra_rows"]


def test_wrong_join_condition_misses_and_adds_rows() -> None:
    student = "SELECT e.name, d.name FROM employees e JOIN departments d ON d.id = e.id"

    assert tags_for(student, LEFT_JOIN) == ["missing_rows", "extra_rows"]


def test_wrong_values() -> None:
    reference = "SELECT name, salary FROM employees"
    student = "SELECT name, salary * 2 FROM employees"

    assert tags_for(student, reference) == ["wrong_values"]


def test_wrong_order_only_when_ordered() -> None:
    reference = "SELECT name FROM employees ORDER BY salary"
    student = "SELECT name FROM employees ORDER BY salary DESC"

    assert tags_for(student, reference, ordered=True) == ["wrong_order"]
    assert tags_for(student, reference, ordered=False) == []
