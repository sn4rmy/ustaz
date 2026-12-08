import time
from dataclasses import asdict, dataclass, replace

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy import Text, exists, literal, select, update
from sqlalchemy.orm import Session

from app.agents.examiner import grade, next_item
from app.agents.mentor import decide
from app.agents.teacher import TeacherInput, TeacherMode, TeacherOutput, teach
from app.config import settings
from app.models import AgentTrace, Attempt, Item, StudySession, Topic
from app.orchestrator.answer_check import Solution, find_solution, without_queries
from app.orchestrator.state import SessionState
from app.student_model import course_mastery, current_p_known, update_mastery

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


class NoErrorToReview(Exception):
    pass


def has_attempt(db: Session, user_id: int, item_id: int) -> bool:
    return bool(
        db.scalar(
            select(
                exists().where(Attempt.user_id == user_id, Attempt.item_id == item_id)
            )
        )
    )


def open_item_id(db: Session, user_id: int, session_item_id: int | None) -> int | None:
    # A task given to the student and not tried yet. Every session of the student
    # is checked, so a new session is not a way to get the solution before trying;
    # giving a task closes the others (examiner_give), so there is at most one.
    item_ids = db.scalars(
        select(StudySession.state["pending_item_id"].as_integer())
        .where(StudySession.user_id == user_id)
        .order_by(StudySession.id.desc())
    ).all()
    candidates = [
        item_id for item_id in [session_item_id, *item_ids] if item_id is not None
    ]
    if not candidates:
        return None
    tried = set(
        db.scalars(
            select(Attempt.item_id).where(
                Attempt.user_id == user_id, Attempt.item_id.in_(candidates)
            )
        )
    )
    return next((item_id for item_id in candidates if item_id not in tried), None)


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
    if state.get("action") == "review_error":
        last_grade = state.get("last_grade")
        if not last_grade or last_grade["correct"]:
            raise NoErrorToReview
        # The review is about a task already tried, so an open new task does not
        # turn it into a hint: the review shows nothing of the new task.
        return {"mode": "review_error"}
    # "Attempt first, hint second": with an open task the Teacher only gives hints,
    # whatever the student asks for.
    mode: TeacherMode = state.get("action") or "explain"
    item_id = open_item_id(
        runtime.context.db, state["student_id"], state.get("pending_item_id")
    )
    if item_id is not None:
        mode = "hint"
    return {"mode": mode, "open_item_id": item_id}


def first_node(state: SessionState) -> str:
    return FIRST_NODE[state["event"]]


def teacher_input(state: SessionState, db: Session) -> TeacherInput:
    mode = state["mode"]
    last_grade = state.get("last_grade") or {}
    # A review is about the task of the last attempt, not the open or current one.
    if mode == "review_error":
        topic_id = last_grade["topic_id"]
        item_id = last_grade["item_id"]
    else:
        topic_id = state.get("current_topic_id")
        # A hint after a wrong attempt is about the task still open in this session.
        item_id = None
        if mode == "hint":
            item_id = state.get("open_item_id") or state.get("pending_item_id")
    item = db.get(Item, item_id) if item_id is not None else None
    # The open task may be of another topic than the one picked in the chat:
    # the Teacher gets the topic of the task, so the hint is about one subject.
    if item is not None:
        topic_id = item.topic_id
    topic = db.get(Topic, topic_id) if topic_id is not None else None
    p_known = None
    if topic_id is not None:
        p_known = current_p_known(db, state["student_id"], topic_id)

    data = TeacherInput(
        mode=mode,
        question=state["user_message"],
        course_id=state["course_id"],
        topic_title=topic.title if topic else None,
        language=state["language"],
        history=state.get("history", []),
        # Only the text of the task: item.answer_key stays here.
        task_prompt=item.prompt if item else None,
        p_known=p_known,
    )
    if mode == "review_error":
        # .get: sessions saved before T31 have last_grade without these fields.
        data.student_query = last_grade.get("answer")
        data.misconception_tags = last_grade.get("tags", [])
        data.sql_error = last_grade.get("error")
    return data


def add_teacher_trace(
    db: Session,
    session_id: int,
    data: TeacherInput,
    output: TeacherOutput,
    solution: Solution | None,
) -> None:
    db.add(
        AgentTrace(
            session_id=session_id,
            agent="teacher",
            input=asdict(data),
            output={
                "text": output.text,
                "citations": output.citations,
                "fragments": [
                    {"chunk_id": fragment.chunk_id, "score": fragment.score}
                    for fragment in output.fragments
                ],
                # The task this reply would have solved; the student did not get it.
                "blocked_item_id": solution.item.id if solution else None,
            },
            model=output.llm.model,
            tokens_in=output.llm.tokens_in,
            tokens_out=output.llm.tokens_out,
            latency_ms=output.llm.latency_ms,
        )
    )


def teacher(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    db = runtime.context.db
    data = teacher_input(state, db)
    topic_id = state.get("current_topic_id")
    output = teach(db, data)
    solution = find_solution(db, output.text, state["student_id"], state["course_id"])
    add_teacher_trace(db, state["session_id"], data, output, solution)

    if solution is not None:
        # "Attempt first": a query of the reply solves a task the student has not
        # solved. The Teacher writes the reply again without that query; it is told
        # only its own query, the answer key stays here.
        data = replace(data, blocked_query=solution.query)
        output = teach(db, data)
        solution = find_solution(
            db, output.text, state["student_id"], state["course_id"]
        )
        if solution is not None:
            output.text = without_queries(output.text)
        add_teacher_trace(db, state["session_id"], data, output, solution)
    # A hint is not an explanation, so the Mentor still suggests to learn the topic.
    explained = list(state.get("explained_topic_ids") or [])
    if topic_id is not None and data.mode == "explain" and topic_id not in explained:
        explained.append(topic_id)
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
    item = next_item(db, topic_id, state["student_id"], state.get("pending_item_id"))
    if item is None:
        # The API answers no_items and does not save this state.
        return {"pending_item_id": None}
    # A student has one open task: the new one closes those open in other sessions.
    db.execute(
        update(StudySession)
        .where(
            StudySession.user_id == state["student_id"],
            StudySession.id != state["session_id"],
        )
        .values(state=StudySession.state.op("-")(literal("pending_item_id", Text)))
    )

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
    first_attempt = not has_attempt(db, state["student_id"], item.id)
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
            "misconception_tags": result.misconception_tags,
        },
        started,
    )
    # After a wrong answer the task stays open, so the student can try again.
    pending_item_id = state.get("pending_item_id")
    if result.correct and pending_item_id == item.id:
        pending_item_id = None
    return {
        "grade": result,
        "first_attempt": first_attempt,
        "pending_item_id": pending_item_id,
        "current_topic_id": item.topic_id,
        # Without the answer key: the Teacher may read it (review_error).
        "last_grade": {
            "attempt_id": attempt.id,
            "item_id": item.id,
            "topic_id": item.topic_id,
            "correct": result.correct,
            "feedback_code": result.feedback_code,
            "tags": result.misconception_tags,
            "answer": answer,
            "error": result.error,
        },
    }


def mentor_update(state: SessionState, runtime: Runtime[TurnContext]) -> SessionState:
    db = runtime.context.db
    last_grade = state["last_grade"]
    topic_id = last_grade["topic_id"]
    started = time.monotonic()
    counted = state["first_attempt"]
    if counted:
        p_before, p_after = update_mastery(
            db, state["student_id"], topic_id, last_grade["correct"]
        )
    else:
        # Only the first attempt at a task counts, as in the data the BKT parameters
        # were fitted on (ml/bkt). A retry after seeing the result says little about
        # knowledge, and sending one right answer again must not raise the mastery.
        p_before = p_after = current_p_known(db, state["student_id"], topic_id)
    mastered = p_after >= settings.mastery_threshold

    add_trace(
        db,
        state["session_id"],
        "mentor",
        {
            "action": "update",
            "topic_id": topic_id,
            "correct": last_grade["correct"],
            "counted": counted,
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
            "counted": counted,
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
