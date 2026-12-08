from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.examiner import TakenResult, check_generated, generate_items
from app.models import AgentTrace, Item, Topic
from app.sandbox import run_query

# The model sees this many bank items of the topic as examples.
EXAMPLES_COUNT = 3


class NoBankItems(Exception):
    pass


@dataclass
class GenerationResult:
    created: list[Item]
    rejected: int


# Not a graph pass: the graph runs one action of a student in a session, and an
# admin generating items has no session (decisions/005-item-generation.md).
def generate_topic_items(
    db: Session, topic: Topic, count: int, difficulty: int, admin_id: int
) -> GenerationResult:
    bank = db.scalars(
        select(Item)
        .where(
            Item.topic_id == topic.id,
            Item.source == "bank",
            Item.fixture.is_not(None),
        )
        .order_by(Item.id)
    ).all()
    if not bank:
        raise NoBankItems
    # All items of a topic use the same training database.
    fixture = bank[0].fixture
    assert fixture is not None
    # Items of the asked difficulty go first: they show the model what it means.
    examples = sorted(bank, key=lambda item: item.difficulty != difficulty)
    examples = examples[:EXAMPLES_COUNT]
    # Generated items too: a second generation must not repeat the first one.
    topic_items = db.scalars(
        select(Item)
        .where(Item.topic_id == topic.id, Item.fixture == fixture)
        .order_by(Item.id)
    ).all()
    existing = [item.prompt for item in topic_items if item not in examples]
    taken = [
        TakenResult(run_query(fixture, item.answer_key), item.ordered)
        for item in topic_items
    ]

    generation = generate_items(
        topic.title, fixture, examples, existing, count, difficulty
    )

    topic_sorts = any(item.ordered for item in bank)
    created: list[Item] = []
    checked: list[dict] = []
    for candidate in generation.items:
        reason = check_generated(candidate, fixture, taken, topic_sorts)
        item_id = None
        if reason is None:
            # The admin asked for this difficulty, so it wins over the model's guess.
            item = Item(
                topic_id=topic.id,
                type="sql_query",
                prompt=candidate.prompt,
                answer_key=candidate.answer_key,
                fixture=fixture,
                difficulty=difficulty,
                ordered=candidate.ordered,
                source="generated",
            )
            db.add(item)
            db.flush()
            created.append(item)
            item_id = item.id
        checked.append(
            {**candidate.model_dump(), "item_id": item_id, "rejected": reason}
        )

    db.add(
        AgentTrace(
            session_id=None,
            agent="examiner",
            input={
                "action": "generate_items",
                "topic_id": topic.id,
                "count": count,
                "difficulty": difficulty,
                "admin_id": admin_id,
                "example_item_ids": [item.id for item in examples],
            },
            output={"llm_calls": generation.llm_calls, "items": checked},
            model=generation.llm.model,
            tokens_in=generation.llm.tokens_in,
            tokens_out=generation.llm.tokens_out,
            latency_ms=generation.llm.latency_ms,
        )
    )
    return GenerationResult(created, len(generation.items) - len(created))
