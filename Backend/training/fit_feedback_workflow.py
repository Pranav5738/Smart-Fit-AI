from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import kruskal
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
)
from sklearn.model_selection import RandomizedSearchCV, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler
FIT_LABELS = ("fit", "large", "small")
NUMERIC_FEATURES = (
    "height_cm",
    "weight_kg",
    "age_years",
    "size",
    "bust_band_cm",
)
CATEGORICAL_FEATURES = (
    "bust_cup",
    "body_type",
    "category",
    "rented_for",
)
REQUIRED_COLUMNS = ("user_id", "item_id", "fit", "size", "category")
MEASUREMENT_COLUMNS = ("height_cm", "weight_kg", "age_years", "bust_band_cm")
RANDOM_STATE = 42


def _normalize_columns(records: pd.DataFrame) -> pd.DataFrame:
    normalized = records.copy()
    normalized.columns = [
        re.sub(r"\s+", "_", str(column).strip().lower())
        for column in normalized.columns
    ]
    return normalized


def _text_series(values: pd.Series) -> pd.Series:
    return values.astype("string").str.strip().replace("", pd.NA)


def load_records(path: Path) -> pd.DataFrame:
    """Load the publisher's JSON-lines file without modifying the source."""
    if not path.is_file():
        raise FileNotFoundError(f"Dataset file does not exist: {path}")
    try:
        records = pd.read_json(path, lines=True)
    except ValueError as exc:
        raise ValueError(
            "Expected the extracted Rent the Runway JSON-lines dataset."
        ) from exc

    records = _normalize_columns(records)
    missing = [column for column in REQUIRED_COLUMNS if column not in records]
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")
    return records


def _number(value: object) -> float:
    if pd.isna(value):
        return np.nan
    match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(match.group()) if match else np.nan


def _height_cm(value: object) -> float:
    if pd.isna(value):
        return np.nan
    text = str(value).strip()
    feet_match = re.fullmatch(
        r"(\d+)\s*['′]\s*(\d{1,2}(?:\.\d+)?)?\s*(?:[\"”″])?",
        text,
    )
    if feet_match:
        feet = float(feet_match.group(1))
        inches = float(feet_match.group(2) or 0)
        return (feet * 12 + inches) * 2.54

    number = _number(value)
    if not np.isfinite(number):
        return np.nan
    return number if number >= 100 else number * 2.54


def _weight_kg(value: object) -> float:
    if pd.isna(value):
        return np.nan
    text = str(value).strip().lower()
    number = _number(text)
    if not np.isfinite(number):
        return np.nan
    if "kg" in text:
        return number
    return number * 0.45359237


def _bust_measurement(value: object) -> tuple[float, str | None]:
    if pd.isna(value):
        return np.nan, None
    match = re.fullmatch(r"\s*(\d{2})\s*([a-zA-Z]{1,2})?\s*", str(value))
    if not match:
        return np.nan, None
    band_cm = float(match.group(1)) * 2.54
    cup = match.group(2).upper() if match.group(2) else None
    return band_cm, cup


def prepare_records(records: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    records = _normalize_columns(records)
    missing = [column for column in REQUIRED_COLUMNS if column not in records]
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")

    prepared = pd.DataFrame(index=records.index)
    prepared["user_id"] = _text_series(records["user_id"])
    prepared["item_id"] = _text_series(records["item_id"])
    prepared["fit"] = _text_series(records["fit"]).str.lower()
    prepared["size"] = pd.to_numeric(records["size"], errors="coerce")
    prepared["category"] = _text_series(records["category"]).str.lower()

    if "brand" in records:
        prepared["brand"] = _text_series(records["brand"])

    if "height" in records:
        prepared["height_cm"] = records["height"].map(_height_cm)
    else:
        prepared["height_cm"] = np.nan
    if "weight" in records:
        prepared["weight_kg"] = records["weight"].map(_weight_kg)
    else:
        prepared["weight_kg"] = np.nan
    if "age" in records:
        prepared["age_years"] = records["age"].map(_number)
    else:
        prepared["age_years"] = np.nan

    bust_values = records["bust_size"] if "bust_size" in records else pd.Series(index=records.index, dtype="object")
    bust_parsed = bust_values.map(_bust_measurement)
    prepared["bust_band_cm"] = bust_parsed.map(lambda value: value[0])
    prepared["bust_cup"] = bust_parsed.map(lambda value: value[1]).astype("string")

    for column in ("body_type", "rented_for"):
        if column in records:
            prepared[column] = _text_series(records[column]).str.lower()
        else:
            prepared[column] = pd.Series(pd.NA, index=records.index, dtype="string")

    valid_target = prepared["fit"].isin(FIT_LABELS)
    valid_user = prepared["user_id"].notna() & prepared["user_id"].ne("")
    usable = valid_target & valid_user
    dropped = int((~usable).sum())
    prepared = prepared.loc[usable].copy()
    if prepared.empty:
        raise ValueError("Dataset contains no rows with a valid fit label and user_id.")
    prepared["fit"] = prepared["fit"].astype(str)
    prepared["user_id"] = prepared["user_id"].astype(str)

    return prepared.reset_index(drop=True), {
        "input_rows": int(len(records)),
        "usable_rows": int(len(prepared)),
        "dropped_missing_user_or_invalid_fit": dropped,
    }


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total <= 0:
        return np.nan, np.nan
    proportion = successes / total
    denominator = 1 + z**2 / total
    center = (proportion + z**2 / (2 * total)) / denominator
    margin = (
        z
        * np.sqrt((proportion * (1 - proportion) + z**2 / (4 * total)) / total)
        / denominator
    )
    return max(0.0, center - margin), min(1.0, center + margin)


def _benjamini_hochberg(p_values: list[float]) -> list[float]:
    if not p_values:
        return []
    values = np.asarray(p_values, dtype=float)
    order = np.argsort(values)
    adjusted = np.empty(len(values), dtype=float)
    running_min = 1.0
    for rank_index in range(len(values) - 1, -1, -1):
        position = order[rank_index]
        rank = rank_index + 1
        running_min = min(running_min, values[position] * len(values) / rank)
        adjusted[position] = min(running_min, 1.0)
    return adjusted.tolist()


def _user_level_summary(prepared: pd.DataFrame) -> pd.DataFrame:
    numeric = [column for column in MEASUREMENT_COLUMNS if column in prepared]
    summary = prepared.groupby("user_id", sort=False)[numeric].median()

    def majority_fit(values: pd.Series) -> str:
        counts = values.value_counts()
        return sorted(counts[counts == counts.max()].index)[0]

    summary["fit"] = prepared.groupby("user_id", sort=False)["fit"].agg(majority_fit)
    return summary.reset_index()


def _comparison_table(user_summary: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for feature in MEASUREMENT_COLUMNS:
        if feature not in user_summary:
            continue
        grouped = [
            user_summary.loc[user_summary["fit"] == label, feature].dropna().to_numpy()
            for label in FIT_LABELS
        ]
        grouped = [values for values in grouped if len(values) >= 2]
        if len(grouped) < 2 or len(np.unique(np.concatenate(grouped))) < 2:
            continue
        statistic, p_value = kruskal(*grouped)
        sample_count = sum(len(values) for values in grouped)
        group_count = len(grouped)
        effect_size = max(0.0, (statistic - group_count + 1) / (sample_count - group_count))
        rows.append(
            {
                "measurement": feature,
                "test": "Kruskal-Wallis",
                "unit_of_analysis": "one median record per user; user's modal fit label",
                "n_users": sample_count,
                "statistic": float(statistic),
                "p_value": float(p_value),
                "epsilon_squared": float(effect_size),
            }
        )
    if rows:
        adjusted = _benjamini_hochberg([row["p_value"] for row in rows])
        for row, q_value in zip(rows, adjusted):
            row["p_value_bh"] = q_value
    return pd.DataFrame(rows)


def _size_bands(size: pd.Series) -> pd.Series:
    numeric_size = pd.to_numeric(size, errors="coerce")
    valid = numeric_size.dropna()
    if valid.nunique() < 2:
        return pd.Series("all", index=size.index, dtype="string")
    edges = np.unique(np.quantile(valid, [0, 0.33, 0.67, 1]))
    if len(edges) < 3:
        return pd.Series("all", index=size.index, dtype="string")
    edges[0] = -np.inf
    edges[-1] = np.inf
    labels = [f"Q{index + 1}" for index in range(len(edges) - 1)]
    return pd.cut(numeric_size, bins=edges, labels=labels, include_lowest=True).astype("string")


def run_eda(
    raw: pd.DataFrame,
    prepared: pd.DataFrame,
    preparation_report: dict[str, int],
    output_dir: Path,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)

    raw_for_missingness = raw.replace(r"^\s*$", pd.NA, regex=True)
    missingness = pd.DataFrame(
        {
            "column": raw.columns,
            "missing_count": raw_for_missingness.isna().sum().to_numpy(),
            "missing_percent": (raw_for_missingness.isna().mean() * 100).round(3).to_numpy(),
        }
    ).sort_values("missing_percent", ascending=False)
    missingness.to_csv(output_dir / "missingness.csv", index=False)
    prepared_missingness = pd.DataFrame(
        {
            "feature": (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES),
            "missing_count": [
                int(prepared[column].isna().sum())
                for column in (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES)
            ],
            "missing_percent": [
                float(prepared[column].isna().mean() * 100)
                for column in (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES)
            ],
        }
    ).sort_values("missing_percent", ascending=False)
    prepared_missingness.to_csv(output_dir / "prepared_feature_missingness.csv", index=False)

    user_summary = _user_level_summary(prepared)
    user_counts = user_summary["fit"].value_counts()
    fit_proportions: dict[str, dict[str, float | int]] = {}
    for label in FIT_LABELS:
        count = int(user_counts.get(label, 0))
        low, high = wilson_interval(count, len(user_summary))
        fit_proportions[label] = {
            "users": count,
            "proportion": count / len(user_summary) if len(user_summary) else 0,
            "ci95_low": low,
            "ci95_high": high,
        }

    outlier_rows = []
    for column in MEASUREMENT_COLUMNS:
        values = pd.to_numeric(prepared[column], errors="coerce").dropna()
        if values.empty:
            continue
        q1, q3 = values.quantile([0.25, 0.75])
        spread = q3 - q1
        low, high = q1 - 1.5 * spread, q3 + 1.5 * spread
        outlier_rows.append(
            {
                "measurement": column,
                "observed": int(len(values)),
                "outliers": int(((values < low) | (values > high)).sum()),
                "outlier_percent": float(((values < low) | (values > high)).mean() * 100),
                "iqr_low": float(low),
                "iqr_high": float(high),
                "action": "flagged for review; not removed automatically",
            }
        )
    outliers = pd.DataFrame(outlier_rows)
    outliers.to_csv(output_dir / "measurement_outliers.csv", index=False)

    correlations = user_summary[list(MEASUREMENT_COLUMNS)].corr(method="spearman")
    correlations.to_csv(output_dir / "spearman_correlations.csv")

    comparisons = _comparison_table(user_summary)
    comparisons.to_csv(output_dir / "group_comparisons.csv", index=False)

    prepared = prepared.copy()
    prepared["size_group"] = _size_bands(prepared["size"])
    size_distribution = (
        prepared.groupby(["size_group", "fit"], observed=True)
        .size()
        .rename("records")
        .reset_index()
    )
    size_distribution.to_csv(output_dir / "fit_by_size_group.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    prepared["fit"].value_counts().reindex(FIT_LABELS, fill_value=0).plot.bar(
        ax=axes[0], title="Fit feedback (records)"
    )
    size_distribution.pivot(index="size_group", columns="fit", values="records").fillna(0).reindex(
        columns=FIT_LABELS, fill_value=0
    ).plot.bar(stacked=True, ax=axes[1], title="Fit feedback by product-size quantile")
    axes[1].set_ylabel("Records")
    fig.tight_layout()
    fig.savefig(output_dir / "fit_and_size_distributions.png", dpi=140)
    plt.close(fig)

    available_measurements = [
        column
        for column in MEASUREMENT_COLUMNS
        if prepared[column].notna().any()
    ]
    if available_measurements:
        columns = min(2, len(available_measurements))
        rows = int(np.ceil(len(available_measurements) / columns))
        fig, axes = plt.subplots(rows, columns, figsize=(6 * columns, 3.5 * rows), squeeze=False)
        for axis, feature in zip(axes.flat, available_measurements):
            prepared[feature].dropna().hist(ax=axis, bins=30)
            axis.set_title(feature.replace("_", " "))
            axis.set_xlabel(feature)
            axis.set_ylabel("Records")
        for axis in axes.flat[len(available_measurements) :]:
            axis.set_visible(False)
        fig.tight_layout()
        fig.savefig(output_dir / "measurement_distributions.png", dpi=140)
        plt.close(fig)

    report: dict[str, Any] = {
        "preparation": preparation_report,
        "unique_users": int(prepared["user_id"].nunique()),
        "fit_label_counts": {label: int(prepared["fit"].eq(label).sum()) for label in FIT_LABELS},
        "user_level_fit_proportions_95ci": fit_proportions,
        "brand_analysis": (
            "The field exists, but brand comparisons are not included in this workflow."
            if "brand" in prepared and prepared["brand"].notna().any()
            else "Not available: the selected Rent the Runway data has no brand field."
        ),
        "statistical_unit": (
            "User-level summaries for confidence intervals and Kruskal-Wallis tests; "
            "descriptive record counts are identified separately."
        ),
    }
    with (output_dir / "eda_summary.json").open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
    return report


def _build_pipeline(
    classifier: Any,
    numeric_features: list[str],
    categorical_features: list[str],
) -> Pipeline:
    transformers: list[tuple[str, Any, list[str]]] = []
    if numeric_features:
        transformers.append(
            (
                "numeric",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="median", add_indicator=True)),
                        ("scale", StandardScaler()),
                    ]
                ),
                numeric_features,
            )
        )
    if categorical_features:
        transformers.append(
            (
                "categorical",
                Pipeline(
                    steps=[
                        ("imputer", SimpleImputer(strategy="constant", fill_value="missing")),
                        ("onehot", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                categorical_features,
            )
        )
    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")
    return Pipeline([("preprocessor", preprocessor), ("classifier", classifier)])


def make_group_cv_splits(
    y: pd.Series,
    groups: pd.Series,
    n_splits: int,
) -> list[tuple[np.ndarray, np.ndarray]]:
    if groups.nunique() < n_splits:
        raise ValueError(
            f"Need at least {n_splits} distinct users for grouped cross-validation."
        )
    splitter = StratifiedGroupKFold(
        n_splits=n_splits,
        shuffle=True,
        random_state=RANDOM_STATE,
    )
    splits = list(splitter.split(np.zeros(len(y)), y, groups))
    all_labels = set(y)
    for train_index, validation_index in splits:
        train_groups = set(groups.iloc[train_index])
        validation_groups = set(groups.iloc[validation_index])
        if train_groups.intersection(validation_groups):
            raise RuntimeError("Grouped split leaked users across train and validation.")
        if set(y.iloc[train_index]) != all_labels or set(y.iloc[validation_index]) != all_labels:
            raise ValueError(
                "Each grouped fold must contain every fit label; reduce CV folds or use more data."
            )
    return splits


def _expected_calibration_error(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    confidence = probabilities.max(axis=1)
    predicted = probabilities.argmax(axis=1)
    correct = (predicted == y_true).astype(float)
    edges = np.linspace(0, 1, 11)
    error = 0.0
    for lower, upper in zip(edges[:-1], edges[1:]):
        mask = (confidence >= lower) & (
            (confidence < upper) if upper < 1 else (confidence <= upper)
        )
        if mask.any():
            error += mask.mean() * abs(correct[mask].mean() - confidence[mask].mean())
    return float(error)


def _calibration_table(
    y_true: np.ndarray,
    probabilities: np.ndarray,
    n_bins: int = 10,
) -> pd.DataFrame:
    confidence = probabilities.max(axis=1)
    predicted = probabilities.argmax(axis=1)
    correct = (predicted == y_true).astype(float)
    edges = np.linspace(0, 1, n_bins + 1)
    rows = []
    for lower, upper in zip(edges[:-1], edges[1:]):
        mask = (confidence >= lower) & (
            (confidence < upper) if upper < 1 else (confidence <= upper)
        )
        if mask.any():
            rows.append(
                {
                    "bin_lower": float(lower),
                    "bin_upper": float(upper),
                    "mean_confidence": float(confidence[mask].mean()),
                    "accuracy": float(correct[mask].mean()),
                    "records": int(mask.sum()),
                }
            )
    return pd.DataFrame(rows)


def _multiclass_brier(y_true: np.ndarray, probabilities: np.ndarray, n_classes: int) -> float:
    one_hot = np.eye(n_classes)[y_true]
    return float(np.mean(np.sum((probabilities - one_hot) ** 2, axis=1)))


def _group_bootstrap_intervals(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    groups: np.ndarray,
    samples: int = 300,
) -> dict[str, list[float]]:
    unique_groups = np.unique(groups)
    rows_by_group = {
        group: np.flatnonzero(groups == group)
        for group in unique_groups
    }
    group_strata: dict[int, list[object]] = {}
    for group in unique_groups:
        group_labels, counts = np.unique(y_true[rows_by_group[group]], return_counts=True)
        modal_label = int(group_labels[np.flatnonzero(counts == counts.max())[0]])
        group_strata.setdefault(modal_label, []).append(group)

    generator = np.random.default_rng(RANDOM_STATE)
    macro_f1_values: list[float] = []
    balanced_accuracy_values: list[float] = []
    for _ in range(samples):
        sampled_groups = np.concatenate(
            [
                generator.choice(group_ids, size=len(group_ids), replace=True)
                for group_ids in group_strata.values()
            ]
        )
        selected = np.concatenate([rows_by_group[group] for group in sampled_groups])
        macro_f1_values.append(
            f1_score(y_true[selected], y_pred[selected], average="macro", zero_division=0)
        )
        balanced_accuracy_values.append(
            balanced_accuracy_score(y_true[selected], y_pred[selected])
        )
    return {
        "macro_f1_95ci": np.quantile(macro_f1_values, [0.025, 0.975]).tolist(),
        "balanced_accuracy_95ci": np.quantile(
            balanced_accuracy_values, [0.025, 0.975]
        ).tolist(),
    }


def _size_group_error_report(
    test_frame: pd.DataFrame,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    all_labels: np.ndarray,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for dimension in ("size_group", "category"):
        if dimension not in test_frame:
            continue
        for group, indexes in test_frame.groupby(dimension, dropna=False, observed=True).groups.items():
            positions = np.asarray(list(indexes), dtype=int)
            if len(positions) == 0:
                continue
            actual = y_true[positions]
            predicted = y_pred[positions]
            has_multiple_labels = len(np.unique(actual)) > 1
            rows.append(
                {
                    "group_by": dimension,
                    "group": str(group),
                    "records": int(len(positions)),
                    "users": int(test_frame.iloc[positions]["user_id"].nunique()),
                    "macro_f1": float(
                        f1_score(
                            actual,
                            predicted,
                            labels=all_labels,
                            average="macro",
                            zero_division=0,
                        )
                    ),
                    "balanced_accuracy": (
                        float(
                            np.mean(
                                [
                                    np.mean(predicted[actual == label] == label)
                                    for label in np.unique(actual)
                                ]
                            )
                        )
                        if has_multiple_labels
                        else None
                    ),
                    "balanced_accuracy_note": (
                        "defined" if has_multiple_labels else "not defined: one observed fit label"
                    ),
                    "accuracy": float(np.mean(actual == predicted)),
                }
            )
    return pd.DataFrame(rows)


def _evaluation(
    y_true: np.ndarray,
    predicted: np.ndarray,
    probabilities: np.ndarray,
    groups: np.ndarray,
    class_labels: list[str],
) -> dict[str, Any]:
    return {
        "macro_f1": float(f1_score(y_true, predicted, average="macro", zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, predicted)),
        "log_loss": float(log_loss(y_true, probabilities, labels=np.arange(len(class_labels)))),
        "multiclass_brier_score": _multiclass_brier(
            y_true, probabilities, len(class_labels)
        ),
        "top_label_ece_10_bins": _expected_calibration_error(y_true, probabilities),
        "macro_f1_and_balanced_accuracy_user_bootstrap_95ci": _group_bootstrap_intervals(
            y_true, predicted, groups
        ),
        "confusion_matrix": confusion_matrix(
            y_true, predicted, labels=np.arange(len(class_labels))
        ).tolist(),
        "class_order": class_labels,
    }


def _model_specs(
    n_classes: int,
    n_jobs: int,
    numeric_features: list[str],
    categorical_features: list[str],
) -> dict[str, tuple[Pipeline, dict[str, list[Any]]]]:
    try:
        from xgboost import XGBClassifier
    except ImportError as exc:
        raise ImportError(
            "XGBoost is required for the full experiment suite; install Backend/requirements.txt."
        ) from exc

    return {
        "logistic_regression": (
            _build_pipeline(
                LogisticRegression(
                    max_iter=1500,
                    class_weight="balanced",
                    random_state=RANDOM_STATE,
                ),
                numeric_features,
                categorical_features,
            ),
            {"classifier__C": [0.1, 1.0, 10.0]},
        ),
        "random_forest": (
            _build_pipeline(
                RandomForestClassifier(
                    n_estimators=250,
                    class_weight="balanced_subsample",
                    random_state=RANDOM_STATE,
                    n_jobs=n_jobs,
                ),
                numeric_features,
                categorical_features,
            ),
            {
                "classifier__max_depth": [None, 16, 24],
                "classifier__min_samples_leaf": [1, 3, 6],
                "classifier__max_features": ["sqrt", 0.8],
            },
        ),
        "xgboost": (
            _build_pipeline(
                XGBClassifier(
                    objective="multi:softprob",
                    num_class=n_classes,
                    eval_metric="mlogloss",
                    tree_method="hist",
                    random_state=RANDOM_STATE,
                    n_jobs=n_jobs,
                ),
                numeric_features,
                categorical_features,
            ),
            {
                "classifier__n_estimators": [150, 250],
                "classifier__max_depth": [3, 5],
                "classifier__learning_rate": [0.05, 0.1],
                "classifier__subsample": [0.8, 1.0],
                "classifier__colsample_bytree": [0.8, 1.0],
            },
        ),
    }


def run_experiments(
    prepared: pd.DataFrame,
    output_dir: Path,
    cv_folds: int = 3,
    search_iterations: int = 4,
    n_jobs: int = 1,
) -> dict[str, Any]:
    feature_columns = [
        column
        for column in (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES)
        if column in prepared and prepared[column].notna().any()
    ]
    if not feature_columns:
        raise ValueError("No non-empty model features were found in the dataset.")

    numeric_features = [column for column in feature_columns if column in NUMERIC_FEATURES]
    categorical_features = [
        column for column in feature_columns if column in CATEGORICAL_FEATURES
    ]
    X = prepared[feature_columns].copy()
    encoder = LabelEncoder()
    y = pd.Series(encoder.fit_transform(prepared["fit"]), index=prepared.index)
    groups = prepared["user_id"]

    holdout_splits = make_group_cv_splits(y, groups, n_splits=5)
    train_indexes, test_indexes = holdout_splits[0]
    X_train, X_test = X.iloc[train_indexes], X.iloc[test_indexes]
    y_train, y_test = y.iloc[train_indexes], y.iloc[test_indexes]
    groups_train, groups_test = groups.iloc[train_indexes], groups.iloc[test_indexes]
    if groups_train.nunique() < cv_folds:
        raise ValueError("The training split has too few users for the requested CV folds.")
    inner_splits = make_group_cv_splits(y_train.reset_index(drop=True), groups_train.reset_index(drop=True), cv_folds)
    class_labels = encoder.classes_.tolist()
    all_labels = np.arange(len(class_labels))
    output_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, Any] = {
        "split": {
            "train_records": int(len(train_indexes)),
            "test_records": int(len(test_indexes)),
            "train_users": int(groups_train.nunique()),
            "test_users": int(groups_test.nunique()),
            "holdout_strategy": "first fold of 5-fold StratifiedGroupKFold, grouped by user_id",
            "cross_validation_strategy": f"{cv_folds}-fold StratifiedGroupKFold, grouped by user_id",
        },
        "experiments": {},
        "estimators": {},
        "test_frame": prepared.iloc[test_indexes].reset_index(drop=True),
        "y_test": y_test.to_numpy(),
    }

    for model_name, (pipeline, parameter_distributions) in _model_specs(
        len(class_labels), n_jobs, numeric_features, categorical_features
    ).items():
        search = RandomizedSearchCV(
            estimator=pipeline,
            param_distributions=parameter_distributions,
            n_iter=min(search_iterations, max(1, np.prod([len(values) for values in parameter_distributions.values()]))),
            scoring="f1_macro",
            cv=inner_splits,
            refit=True,
            random_state=RANDOM_STATE,
            n_jobs=n_jobs,
            error_score="raise",
            return_train_score=False,
        )
        search.fit(X_train, y_train)

        calibration_splits = make_group_cv_splits(
            y_train.reset_index(drop=True),
            groups_train.reset_index(drop=True),
            cv_folds,
        )
        calibrated = CalibratedClassifierCV(
            estimator=search.best_estimator_,
            method="sigmoid",
            cv=calibration_splits,
            ensemble=True,
        )
        calibrated.fit(X_train, y_train)

        raw_predictions = search.best_estimator_.predict(X_test)
        raw_probabilities = search.best_estimator_.predict_proba(X_test)
        calibrated_predictions = calibrated.predict(X_test)
        calibrated_probabilities = calibrated.predict_proba(X_test)
        raw_metrics = _evaluation(
            y_test.to_numpy(),
            raw_predictions,
            raw_probabilities,
            groups_test.to_numpy(),
            class_labels,
        )
        calibrated_metrics = _evaluation(
            y_test.to_numpy(),
            calibrated_predictions,
            calibrated_probabilities,
            groups_test.to_numpy(),
            class_labels,
        )
        reliability = _calibration_table(y_test.to_numpy(), calibrated_probabilities)
        reliability.to_csv(output_dir / f"{model_name}_calibration.csv", index=False)

        test_frame = prepared.iloc[test_indexes].reset_index(drop=True).copy()
        test_frame["size_group"] = _size_bands(test_frame["size"])
        subgroup = _size_group_error_report(
            test_frame,
            y_test.to_numpy(),
            calibrated_predictions,
            all_labels,
        )
        subgroup.to_csv(output_dir / f"{model_name}_subgroup_metrics.csv", index=False)

        error_frame = test_frame.copy()
        error_frame["fit_actual"] = encoder.inverse_transform(y_test.to_numpy())
        error_frame["fit_predicted"] = encoder.inverse_transform(calibrated_predictions)
        error_frame["confidence"] = calibrated_probabilities.max(axis=1)
        error_columns = [
            column
            for column in (
                "item_id",
                "category",
                "size",
                "size_group",
                "body_type",
                "age_years",
                "fit_actual",
                "fit_predicted",
                "confidence",
            )
            if column in error_frame
        ]
        error_frame.loc[
            error_frame["fit_actual"] != error_frame["fit_predicted"], error_columns
        ].to_csv(output_dir / f"{model_name}_misclassified_cases.csv", index=False)

        result = {
            "best_params": search.best_params_,
            "best_cv_macro_f1": float(search.best_score_),
            "uncalibrated": raw_metrics,
            "calibrated": calibrated_metrics,
        }
        results["experiments"][model_name] = result
        results["estimators"][model_name] = {
            "best_estimator": search.best_estimator_,
            "calibrated_estimator": calibrated,
        }

        matrix = np.asarray(calibrated_metrics["confusion_matrix"])
        fig, axis = plt.subplots(figsize=(5, 4))
        image = axis.imshow(matrix, cmap="Blues")
        axis.set(
            xticks=all_labels,
            yticks=all_labels,
            xticklabels=class_labels,
            yticklabels=class_labels,
            xlabel="Predicted fit",
            ylabel="Observed fit",
            title=f"{model_name.replace('_', ' ').title()} (calibrated)",
        )
        for row in range(matrix.shape[0]):
            for column in range(matrix.shape[1]):
                axis.text(column, row, str(matrix[row, column]), ha="center", va="center")
        fig.colorbar(image, ax=axis)
        fig.tight_layout()
        fig.savefig(output_dir / f"{model_name}_confusion_matrix.png", dpi=140)
        plt.close(fig)

        fig, axis = plt.subplots(figsize=(5, 4))
        axis.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Perfect calibration")
        if not reliability.empty:
            axis.plot(
                reliability["mean_confidence"],
                reliability["accuracy"],
                marker="o",
                label="Model",
            )
        axis.set(
            xlabel="Mean predicted confidence",
            ylabel="Observed accuracy",
            title=f"{model_name.replace('_', ' ').title()} reliability",
            xlim=(0, 1),
            ylim=(0, 1),
        )
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / f"{model_name}_reliability.png", dpi=140)
        plt.close(fig)

    report = {
        "split": results["split"],
        "models": results["experiments"],
        "feature_columns": feature_columns,
        "test_evaluation_note": (
            "Only the user-grouped holdout is used for reported test metrics. "
            "Calibration is fitted on grouped folds from the training partition."
        ),
    }
    with (output_dir / "model_evaluation.json").open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
    return results


def run_workflow(
    dataset_path: Path,
    output_dir: Path,
    cv_folds: int = 3,
    search_iterations: int = 4,
    n_jobs: int = 1,
) -> dict[str, Any]:
    raw = load_records(dataset_path)
    prepared, preparation_report = prepare_records(raw)
    eda = run_eda(raw, prepared, preparation_report, output_dir)
    experiments = run_experiments(
        prepared,
        output_dir,
        cv_folds=cv_folds,
        search_iterations=search_iterations,
        n_jobs=n_jobs,
    )
    return {"eda": eda, **experiments}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run offline EDA and grouped fit-feedback model experiments."
    )
    parser.add_argument("--data", required=True, type=Path, help="Extracted JSON-lines dataset")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("training/results"),
        help="Directory for local reports and plots",
    )
    parser.add_argument("--cv-folds", type=int, default=3)
    parser.add_argument("--search-iterations", type=int, default=4)
    parser.add_argument("--n-jobs", type=int, default=1)
    args = parser.parse_args()

    if args.cv_folds < 2:
        parser.error("--cv-folds must be at least 2")
    if args.search_iterations < 1:
        parser.error("--search-iterations must be at least 1")
    if args.n_jobs < 1:
        parser.error("--n-jobs must be at least 1")

    result = run_workflow(
        args.data,
        args.output_dir,
        cv_folds=args.cv_folds,
        search_iterations=args.search_iterations,
        n_jobs=args.n_jobs,
    )
    print(json.dumps({"eda": result["eda"], "experiments": result["experiments"]}, indent=2))


if __name__ == "__main__":
    main()
