from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Chunk, Course, Item, Material, Topic
from app.rag import add_material
from app.scripts.seed import (
    MATERIALS_DIR,
    TOPICS,
    add_items,
    load_items,
    material_title,
    update_materials,
)


@pytest.fixture
def db(
    client: TestClient,
    test_engine: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Session]:
    # The client fixture truncates the tables after the test.
    monkeypatch.setattr(settings, "materials_dir", str(tmp_path))
    with Session(test_engine) as db:
        db.add(Course(title="SQL", language="ru"))
        db.flush()
        db.add_all(
            Topic(course_id=1, title=title, position=position)
            for position, title in enumerate(TOPICS, start=1)
        )
        db.commit()
        yield db


def count_items(db: Session) -> int:
    return db.scalar(select(func.count(Item.id)))


def test_add_items_adds_only_missing_items(db: Session) -> None:
    items = load_items()
    total = sum(len(topic_items) for topic_items in items.values())
    join_topic = db.scalar(select(Topic).where(Topic.title == "JOIN"))
    db.add(Item(topic_id=join_topic.id, type="sql_query", **items["JOIN"][0]))
    db.commit()

    assert add_items(db, course_id=1) == total - 1
    db.commit()
    assert count_items(db) == total

    assert add_items(db, course_id=1) == 0
    db.commit()
    assert count_items(db) == total


def test_update_materials_replaces_chunks_and_keeps_ids(db: Session) -> None:
    seed_paths = sorted(MATERIALS_DIR.glob("*.md"))
    first = seed_paths[0]
    old, _ = add_material(
        db, 1, material_title(first), "old.md", b"old text", uploaded_by=None
    )
    own, _ = add_material(
        db, 1, "Admin notes", "own.md", b"admin text", uploaded_by=None
    )
    db.commit()

    assert update_materials(db, course_id=1) == len(seed_paths)
    db.commit()

    titles = db.scalars(select(Material.title).order_by(Material.id)).all()
    assert titles[:2] == [material_title(first), "Admin notes"]
    assert len(titles) == len(seed_paths) + 1
    old_chunks = db.scalars(
        select(Chunk.text).where(Chunk.material_id == old.id).order_by(Chunk.position)
    ).all()
    assert old_chunks[0].startswith(f"# {material_title(first)}")
    assert "old text" not in old_chunks
    assert Path(db.get_one(Material, old.id).file_path).read_bytes() == (
        first.read_bytes()
    )
    own_chunks = db.scalars(select(Chunk.text).where(Chunk.material_id == own.id))
    assert own_chunks.all() == ["admin text"]
