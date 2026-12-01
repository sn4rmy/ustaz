import argparse
import json
from dataclasses import asdict
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Course, Item, Material, Topic
from app.rag import add_material, replace_material
from app.student_model import default_params

COURSE_TITLE = "Базы данных (SQL)"
TOPICS = [
    "SELECT и WHERE",
    "Сортировка и LIMIT",
    "Агрегаты и GROUP BY",
    "JOIN",
    "Подзапросы",
]
SEED_DIR = Path(__file__).resolve().parents[2] / "seed"
MATERIALS_DIR = SEED_DIR / "materials"
FIXTURE_PATH = SEED_DIR / "fixture.sql"
ITEMS_PATH = SEED_DIR / "items.json"


def material_title(path: Path) -> str:
    # The first line of a seed file is its heading: "# Конспект: JOIN".
    first_line = path.read_text(encoding="utf-8").splitlines()[0]
    return first_line.lstrip("#").strip()


def create_course(db: Session) -> Course:
    course = Course(title=COURSE_TITLE, language="ru")
    db.add(course)
    db.flush()
    bkt_params = asdict(default_params())
    db.add_all(
        Topic(
            course_id=course.id, title=title, position=position, bkt_params=bkt_params
        )
        for position, title in enumerate(TOPICS, start=1)
    )
    update_materials(db, course.id)
    return course


def update_materials(db: Session, course_id: int) -> int:
    # A seed file replaces the course material with the same title or becomes a new
    # one. Materials uploaded by the admin under other titles are not touched.
    paths = sorted(MATERIALS_DIR.glob("*.md"))
    for path in paths:
        title = material_title(path)
        material = db.scalar(
            select(Material).where(
                Material.course_id == course_id, Material.title == title
            )
        )
        if material is None:
            _, chunks_count = add_material(
                db, course_id, title, path.name, path.read_bytes(), uploaded_by=None
            )
        else:
            chunks_count = replace_material(db, material, path.name, path.read_bytes())
        print(f"{title}: {chunks_count} chunks")
    return len(paths)


def load_items() -> dict[str, list[dict]]:
    return json.loads(ITEMS_PATH.read_text(encoding="utf-8"))


def add_items(db: Session, course_id: int) -> int:
    fixture = FIXTURE_PATH.read_text(encoding="utf-8")
    items_by_topic = load_items()
    added = 0
    for topic in db.scalars(select(Topic).where(Topic.course_id == course_id)):
        # An item is matched by its text, so a second run adds only new items.
        # Editing the text of a seeded item adds it again instead of changing it.
        prompts = set(db.scalars(select(Item.prompt).where(Item.topic_id == topic.id)))
        for data in items_by_topic.get(topic.title, []):
            if data["prompt"] in prompts:
                continue
            db.add(Item(topic_id=topic.id, type="sql_query", fixture=fixture, **data))
            added += 1
    return added


def update_bkt_params(db: Session, course_id: int) -> int:
    bkt_params = asdict(default_params())
    topics = db.scalars(select(Topic).where(Topic.course_id == course_id)).all()
    for topic in topics:
        topic.bkt_params = bkt_params
    return len(topics)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the demo course.")
    parser.add_argument(
        "--update-bkt",
        action="store_true",
        help="overwrite BKT parameters of existing topics from seed/bkt_params.json",
    )
    parser.add_argument(
        "--update-materials",
        action="store_true",
        help="re-embed course materials from seed/materials and add missing ones",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        course = db.scalar(select(Course).where(Course.title == COURSE_TITLE))
        if course is None:
            course = create_course(db)
            print(f"Course {COURSE_TITLE!r} created, id {course.id}.")
        else:
            print(f"Course {COURSE_TITLE!r} already exists, id {course.id}.")
            if args.update_materials:
                print(f"Materials updated: {update_materials(db, course.id)}.")
        print(f"Items added: {add_items(db, course.id)}.")
        if args.update_bkt:
            print(f"BKT parameters updated: {update_bkt_params(db, course.id)} topics.")
        # One commit: a failed embedding call leaves no half-seeded course.
        db.commit()


if __name__ == "__main__":
    main()
