# No app imports here: ml/notebooks/bkt.ipynb loads this file to compare it with pyBKT.
import json
from dataclasses import dataclass
from pathlib import Path

# Medians of the parameters fitted on open datasets, see ml/bkt/results.md.
DEFAULT_PARAMS_PATH = Path(__file__).resolve().parents[2] / "seed" / "bkt_params.json"


@dataclass(frozen=True)
class BktParams:
    prior: float
    learn: float
    guess: float
    slip: float


def default_params() -> BktParams:
    return BktParams(**json.loads(DEFAULT_PARAMS_PATH.read_text(encoding="utf-8")))


def update(p_known: float, correct: bool, params: BktParams) -> float:
    # Bayes rule: how likely the student knows the topic, given this answer.
    if correct:
        knows = p_known * (1 - params.slip)
        does_not_know = (1 - p_known) * params.guess
    else:
        knows = p_known * params.slip
        does_not_know = (1 - p_known) * (1 - params.guess)
    p_after_answer = knows / (knows + does_not_know)
    # The attempt itself is practice: the student may learn the topic now.
    return p_after_answer + (1 - p_after_answer) * params.learn
