from app.agents.mentor import MentorDecision, decide
from app.student_model import TopicMastery

THRESHOLD = 0.95


def topic(topic_id: int, p_known: float, attempts_count: int = 0) -> TopicMastery:
    return TopicMastery(
        topic_id=topic_id,
        title=f"Topic {topic_id}",
        position=topic_id,
        p_known=p_known,
        attempts_count=attempts_count,
    )


def suggestion(action: str, topic_id: int, p_known: float) -> MentorDecision:
    return MentorDecision(action, topic_id, f"Topic {topic_id}", p_known, THRESHOLD)


COURSE_DONE = MentorDecision("course_done", None, None, None, THRESHOLD)


def test_new_topic_is_learned_first() -> None:
    topics = [topic(1, 0.6), topic(2, 0.6)]

    assert decide(topics, [], 2, THRESHOLD) == suggestion("learn", 2, 0.6)


def test_without_current_topic_first_unmastered_is_taken() -> None:
    topics = [topic(1, 0.97, 4), topic(2, 0.6), topic(3, 0.6)]

    assert decide(topics, [], None, THRESHOLD) == suggestion("learn", 2, 0.6)


def test_unknown_current_topic_works_like_none() -> None:
    topics = [topic(1, 0.6)]

    assert decide(topics, [], 99, THRESHOLD) == suggestion("learn", 1, 0.6)


def test_explained_topic_below_threshold_is_practiced() -> None:
    topics = [topic(1, 0.6)]

    assert decide(topics, [1], 1, THRESHOLD) == suggestion("practice", 1, 0.6)


def test_topic_with_attempts_is_practiced_without_explanation() -> None:
    # The student went straight to tasks; the Mentor does not send them back.
    topics = [topic(1, 0.4, 1)]

    assert decide(topics, [], 1, THRESHOLD) == suggestion("practice", 1, 0.4)


def test_mastered_topic_leads_to_next_unmastered() -> None:
    topics = [topic(1, 0.97, 4), topic(2, 0.6)]

    assert decide(topics, [1], 1, THRESHOLD) == suggestion("next_topic", 2, 0.6)


def test_gap_in_earlier_topic_comes_before_later_ones() -> None:
    topics = [topic(1, 0.6), topic(2, 0.97, 4), topic(3, 0.6)]

    assert decide(topics, [2], 2, THRESHOLD) == suggestion("next_topic", 1, 0.6)


def test_threshold_itself_counts_as_mastered() -> None:
    topics = [topic(1, THRESHOLD, 3), topic(2, 0.6)]

    assert decide(topics, [1], 1, THRESHOLD).action == "next_topic"


def test_all_mastered_is_course_done() -> None:
    topics = [topic(1, 0.97, 4), topic(2, 0.96, 3)]

    assert decide(topics, [1, 2], 2, THRESHOLD) == COURSE_DONE
    assert decide(topics, [], None, THRESHOLD) == COURSE_DONE


def test_course_without_topics_is_done() -> None:
    assert decide([], [], None, THRESHOLD) == COURSE_DONE
