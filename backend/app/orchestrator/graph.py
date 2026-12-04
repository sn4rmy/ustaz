import time
from dataclasses import asdict, dataclass

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.agents.examiner import grade, next_item
from app.agents.mentor import decide
from app.agents.teacher import TeacherInput, TeacherMode, teach
from app.config import settings
from app.models import AgentTrace, Attempt, Item, Topic
from app.orchestrator.state import SessionState
from app.student_model import course_mastery, update_mastery

# SPEC 10: no more than 6 graph steps per student action.
MAX_STEPS = 6

FIRST_NODE = {
    "message": "teacher",
    "next": "mentor_plan",
    "give_item": "examiner_give",
    "attempt": "examiner_grade",
}


@dataclass
class TurnContext:
    db: Session


def has_attempt(db: Session, user_id: int, item_id: int) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(Attempt.user_id == user_id, Attempt.item_id == item_id)
            )
        )
    )


def add_trace(
    db: Session, session_id: int, agent: str, data: dict, output: dict, started: float
) -> None:
    # For steps without an LLM call: the Examiner in the sandbox and the Mentor.
    db.add(
        AgentTrace(
            session_id=session_id,
            agent=agent,
            input=data,
            output=output,
            model=None,
            latency_ms=round((time.monotonic() - started) * 1000),
        )
    )


def route(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    if state["event"] != "message":
        return {}
    # "Attempt first, hint second": with an open task the Teacher only gives hints,
    # whatever the student asks for.
    mode: TeacherMode = state.get("action") or "explain"
    item_id = state.get("pending_item_id")
    if item_id is not None and not has_attempt(
        runtime.context.db, state["student_id"], item_id
    ):
        mode = "hint"
    return {"mode": mode}


def first_node(state: SessionState) -> str:
    return FIRST_NODE[state["event"]]


def teacher(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    db = runtime.context.db
    topic_id = state.get("current_topic_id")
    topic = db.get(Topic, topic_id) if topic_id is not None else None
    item_id = state.get("pending_item_id")
    item = db.get(Item, item_id) if item_id is not None else None

    data = TeacherInput(
        mode=state["mode"],
        question=state["user_message"],
        course_id=state["course_id"],
        topic_title=topic.title if topic else None,
        language=state["language"],
        history=state.get("history", []),
        task_prompt=item.prompt if item and state["mode"] == "hint" else None,
    )
    output = teach(db, data)

    db.add(
        AgentTrace(
            session_id=state["session_id"],
            agent="teacher",
            input=asdict(data),
            output={
                "text": output.text,
                "citations": output.citations,
                "fragments": [
                    {"chunk_id": fragment.chunk_id, "score": fragment.score}
                    for fragment in output.fragments
                ],
            },
            model=output.llm.model,
            tokens_in=output.llm.tokens_in,
            tokens_out=output.llm.tokens_out,
            latency_ms=output.llm.latency_ms,
        )
    )
    # A hint is not an explanation, so the Mentor still suggests to learn the topic.
    explained = list(state.get("explained_topic_ids") or [])
    if topic and state["mode"] == "explain" and topic.id not in explained:
        explained.append(topic.id)
    return {
        "teacher_output": {
            "agent": "teacher",
            "content": output.text,
            "citations": output.citations,
        },
        "explained_topic_ids": explained,
    }


def examiner_give(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    db = runtime.context.db
    topic_id = state["current_topic_id"]
    started = time.monotonic()
    item = next_item(db, topic_id, state["student_id"])
    if item is None:
        # The API answers no_items and does not save this state.
        return {"pending_item_id": None}

    add_trace(
        db,
        state["session_id"],
        "examiner",
        {"action": "next_item", "topic_id": topic_id},
        {"item_id": item.id},
        started,
    )
    return {"pending_item_id": item.id}


def examiner_grade(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    db = runtime.context.db
    item = db.get_one(Item, state["item_id"])
    answer = state["answer"]
    started = time.monotonic()
    result = grade(item, answer)
    attempt = Attempt(
        user_id=state["student_id"],
        item_id=item.id,
        answer=answer,
        correct=result.correct,
        score=result.score,
        misconception_tags=result.misconception_tags,
    )
    db.add(attempt)
    db.flush()

    add_trace(
        db,
        state["session_id"],
        "examiner",
        {"action": "grade", "item_id": item.id, "answer": answer},
        {
            "attempt_id": attempt.id,
            "correct": result.correct,
            "feedback_code": result.feedback_code,
            "error": result.error,
        },
        started,
    )
    # After a wrong answer the task stays open, so the student can try again.
    pending_item_id = state.get("pending_item_id")
    if result.correct and pending_item_id == item.id:
        pending_item_id = None
    return {
        "grade": result,
        "pending_item_id": pending_item_id,
        "current_topic_id": item.topic_id,
        # Without the answer key: the Teacher may read it (review_error).
        "last_grade": {
            "attempt_id": attempt.id,
            "item_id": item.id,
            "topic_id": item.topic_id,
            "correct": result.correct,
            "feedback_code": result.feedback_code,
        },
    }


def mentor_update(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    db = runtime.context.db
    last_grade = state["last_grade"]
    topic_id = last_grade["topic_id"]
    started = time.monotonic()
    p_before, p_after = update_mastery(
        db, state["student_id"], topic_id, last_grade["correct"]
    )
    mastered = p_after >= settings.mastery_threshold

    add_trace(
        db,
        state["session_id"],
        "mentor",
        {
            "action": "update",
            "topic_id": topic_id,
            "correct": last_grade["correct"],
            "p_known": p_before,
        },
        {"p_known": p_after, "mastered": mastered},
        started,
    )
    return {
        "mastery_change": {
            "topic_id": topic_id,
            "p_before": p_before,
            "p_after": p_after,
            "mastered": mastered,
        }
    }


def mentor_plan(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    db = runtime.context.db
    started = time.monotonic()
    topics = course_mastery(db, state["student_id"], state["course_id"])
    explained = state.get("explained_topic_ids") or []
    current_topic_id = state.get("current_topic_id")
    decision = decide(topics, explained, current_topic_id, settings.mastery_threshold)
    # JSON keys are strings, so the snapshot uses them too.
    snapshot = {str(topic.topic_id): topic.p_known for topic in topics}

    add_trace(
        db,
        state["session_id"],
        "mentor",
        {
            "action": "plan",
            "current_topic_id": current_topic_id,
            "explained_topic_ids": explained,
            "mastery": snapshot,
        },
        asdict(decision),
        started,
    )
    return {"mentor_decision": decision, "mastery": snapshot}


def respond(state: SessionState) -> SessionState:
    # The one exit of the graph. A chat message gets the Teacher's text; for the
    # other events the API reads mentor_decision, grade and mastery_change.
    if state["event"] == "message":
        return {"reply": state["teacher_output"]}
    return {}


def build_graph() -> StateGraph:
    graph = StateGraph(SessionState, context_schema=TurnContext)
    graph.add_node("route", route)
    graph.add_node("teacher", teacher)
    graph.add_node("examiner_give", examiner_give)
    graph.add_node("examiner_grade", examiner_grade)
    graph.add_node("mentor_update", mentor_update)
    graph.add_node("mentor_plan", mentor_plan)
    graph.add_node("respond", respond)
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", first_node, list(FIRST_NODE.values()))
    graph.add_edge("teacher", "respond")
    graph.add_edge("examiner_give", "respond")
    graph.add_edge("examiner_grade", "mentor_update")
    graph.add_edge("mentor_update", "mentor_plan")
    graph.add_edge("mentor_plan", "respond")
    graph.add_edge("respond", END)
    return graph


turn_graph = build_graph().compile()


def run_turn(db: Session, state: SessionState) -> SessionState:
    return turn_graph.invoke(
        state, {"recursion_limit": MAX_STEPS}, context=TurnContext(db)
    )
