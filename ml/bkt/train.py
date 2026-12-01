import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from pyBKT.models import Model
from sklearn.metrics import mean_squared_error, roc_auc_score
from sklearn.model_selection import KFold

ML_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ML_DIR / "data"
RESULTS_PATH = ML_DIR / "bkt" / "results.md"
RESULTS_CSV_PATH = ML_DIR / "bkt" / "results.csv"
PARAMS_PATH = ML_DIR / "bkt" / "params.json"

SEED = 42
FOLDS = 5
NUM_FITS = 3
TOP_SKILLS = 15
COLUMNS = ["order_id", "user_id", "skill_name", "correct"]
# Cognitive Tutor uses other column names for the same things.
CT_COLUMNS = {
    "Row": "order_id",
    "Anon Student Id": "user_id",
    "KC(Default)": "skill_name",
    "Correct First Attempt": "correct",
}


def load_assistments() -> pd.DataFrame:
    df = pd.read_csv(
        DATA_DIR / "as.csv", encoding="latin", usecols=COLUMNS, low_memory=False
    )
    df = df.dropna(subset=["skill_name"])
    top_skills = df["skill_name"].value_counts().head(TOP_SKILLS).index
    return df[df["skill_name"].isin(top_skills)]


def load_cognitive_tutor() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "ct.csv", encoding="latin", usecols=list(CT_COLUMNS))
    df = df.rename(columns=CT_COLUMNS)
    return df.dropna(subset=["skill_name"])


def add_baseline(df: pd.DataFrame) -> pd.DataFrame:
    # Share of the student's correct answers on the skill before this attempt.
    df = df.sort_values("order_id")
    answers = df.groupby(["user_id", "skill_name"])["correct"]
    correct_before = answers.cumsum() - df["correct"]
    attempts_before = answers.cumcount()
    df["baseline"] = (correct_before / attempts_before).where(attempts_before > 0, 0.5)
    return df


def predict_out_of_fold(df: pd.DataFrame) -> pd.DataFrame:
    # Folds split students, not rows: a test student is never seen in training.
    students = df["user_id"].unique()
    folds = KFold(n_splits=FOLDS, shuffle=True, random_state=SEED)
    predictions = []
    for fold, (train_idx, test_idx) in enumerate(folds.split(students), start=1):
        started = time.time()
        is_test = df["user_id"].isin(students[test_idx])
        model = Model(seed=SEED, num_fits=NUM_FITS, parallel=False)
        model.fit(data=df[~is_test])
        predictions.append(model.predict(data=df[is_test]))
        print(f"  fold {fold}/{FOLDS}: {time.time() - started:.0f} s", flush=True)
    return pd.concat(predictions)


def rmse(correct: pd.Series, predicted: pd.Series) -> float:
    return float(np.sqrt(mean_squared_error(correct, predicted)))


def score(predictions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for skill, group in predictions.groupby("skill_name"):
        rows.append(
            {
                "skill": skill,
                "rows": len(group),
                "students": group["user_id"].nunique(),
                "bkt_auc": roc_auc_score(
                    group["correct"], group["correct_predictions"]
                ),
                "bkt_rmse": rmse(group["correct"], group["correct_predictions"]),
                "base_auc": roc_auc_score(group["correct"], group["baseline"]),
                "base_rmse": rmse(group["correct"], group["baseline"]),
            }
        )
    return pd.DataFrame(rows).sort_values("rows", ascending=False)


def fit_params(df: pd.DataFrame) -> pd.DataFrame:
    model = Model(seed=SEED, num_fits=NUM_FITS, parallel=False)
    model.fit(data=df)
    rows = []
    for skill, fitted in model.fit_model.items():
        rows.append(
            {
                "skill": skill,
                "prior": float(fitted["prior"]),
                "learn": float(fitted["learns"][0]),
                "guess": float(fitted["guesses"][0]),
                "slip": float(fitted["slips"][0]),
            }
        )
    return pd.DataFrame(rows)


def evaluate(name: str, df: pd.DataFrame) -> pd.DataFrame:
    print(f"{name}: {len(df)} rows, {df['skill_name'].nunique()} skills", flush=True)
    predictions = predict_out_of_fold(add_baseline(df))
    scores = score(predictions)
    scores.insert(0, "dataset", name)
    return scores


def metrics_table(scores: pd.DataFrame) -> list[str]:
    lines = [
        "| Навык | Строк | BKT AUC | Базовый AUC | BKT RMSE | Базовый RMSE |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in scores.itertuples():
        lines.append(
            f"| {row.skill} | {row.rows} | {row.bkt_auc:.3f} | {row.base_auc:.3f} "
            f"| {row.bkt_rmse:.3f} | {row.base_rmse:.3f} |"
        )
    mean = scores[["bkt_auc", "base_auc", "bkt_rmse", "base_rmse"]].mean()
    lines.append(
        f"| **Среднее** | {scores['rows'].sum()} | **{mean.bkt_auc:.3f}** "
        f"| **{mean.base_auc:.3f}** | **{mean.bkt_rmse:.3f}** "
        f"| **{mean.base_rmse:.3f}** |"
    )
    return lines


def params_table(params: pd.DataFrame, medians: dict[str, float]) -> list[str]:
    lines = [
        "| Навык | prior | learn | guess | slip |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in params.itertuples():
        lines.append(
            f"| {row.skill} | {row.prior:.3f} | {row.learn:.3f} "
            f"| {row.guess:.3f} | {row.slip:.3f} |"
        )
    lines.append(
        f"| **Медиана** | **{medians['prior']:.3f}** | **{medians['learn']:.3f}** "
        f"| **{medians['guess']:.3f}** | **{medians['slip']:.3f}** |"
    )
    return lines


def write_results(
    as_scores: pd.DataFrame,
    ct_scores: pd.DataFrame,
    params: pd.DataFrame,
    medians: dict[str, float],
) -> None:
    lines = [
        "# BKT: результаты",
        "",
        f"Кросс-валидация по студентам, {FOLDS} фолдов; pyBKT `Model(seed={SEED}, "
        f"num_fits={NUM_FITS})`. Базовый уровень — доля верных ответов студента "
        "по навыку до текущей попытки (на первой — 0.5), считается на тех же "
        "тестовых строках. Метрики — по предсказанию правильности каждого ответа.",
        "",
        f"## ASSISTments 2009–2010, {TOP_SKILLS} самых частых навыков",
        "",
        *metrics_table(as_scores),
        "",
        "## Cognitive Tutor, все навыки",
        "",
        *metrics_table(ct_scores),
        "",
        "## Параметры (ASSISTments, обучение на всех строках навыка)",
        "",
        *params_table(params, medians),
        "",
        "Медианы записаны в `params.json` — начальные параметры тем курса.",
        "",
    ]
    RESULTS_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    started = time.time()
    as_data = load_assistments()
    as_scores = evaluate("ASSISTments", as_data)
    ct_scores = evaluate("Cognitive Tutor", load_cognitive_tutor())

    print("Fitting parameters on all ASSISTments rows", flush=True)
    params = fit_params(as_data)
    params = params.set_index("skill").loc[as_scores["skill"]].reset_index()
    medians = {
        name: round(float(params[name].median()), 4)
        for name in ["prior", "learn", "guess", "slip"]
    }

    pd.concat([as_scores, ct_scores]).to_csv(RESULTS_CSV_PATH, index=False)
    write_results(as_scores, ct_scores, params, medians)
    PARAMS_PATH.write_text(json.dumps(medians, indent=2) + "\n", encoding="utf-8")
    print(f"Done in {(time.time() - started) / 60:.0f} min: {medians}")


if __name__ == "__main__":
    main()
