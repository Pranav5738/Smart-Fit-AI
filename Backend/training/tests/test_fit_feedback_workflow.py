from __future__ import annotations

import pandas as pd

from training.fit_feedback_workflow import (
    load_records,
    make_group_cv_splits,
    prepare_records,
    run_eda,
)


def _records() -> pd.DataFrame:
    labels = ["fit", "large", "small"]
    rows = []
    for index in range(30):
        rows.append(
            {
                "user_id": f"user-{index}",
                "item_id": f"item-{index % 5}",
                "fit": labels[index % len(labels)],
                "size": index + 1,
                "category": ["dress", "tops", "pants"][index % 3],
                "height": f"5' {4 + index % 5}\"",
                "weight": f"{120 + index}lbs",
                "age": 20 + index,
                "bust size": f"34{['a', 'b', 'c'][index % 3]}",
                "body type": ["pear", "hourglass", "athletic"][index % 3],
                "rented for": "work",
                "review_text": "must not be a model feature",
            }
        )
    rows.append(
        {
            "user_id": "user-invalid",
            "item_id": "item-invalid",
            "fit": "unknown",
            "size": 1,
            "category": "tops",
        }
    )
    rows.append(
        {
            "user_id": "",
            "item_id": "item-no-user",
            "fit": "fit",
            "size": 1,
            "category": "tops",
        }
    )
    return pd.DataFrame(rows)


def test_prepare_records_normalizes_source_columns_and_units() -> None:
    prepared, report = prepare_records(_records())

    assert len(prepared) == 30
    assert report == {
        "input_rows": 32,
        "usable_rows": 30,
        "dropped_missing_user_or_invalid_fit": 2,
    }
    assert prepared.loc[0, "height_cm"] == 162.56
    assert round(prepared.loc[0, "weight_kg"], 2) == 54.43
    assert prepared.loc[0, "bust_band_cm"] == 86.36
    assert prepared.loc[0, "bust_cup"] == "A"
    assert "review_text" not in prepared.columns


def test_load_records_reads_json_lines_and_normalizes_headers(tmp_path) -> None:
    dataset_path = tmp_path / "rtr.json"
    _records().iloc[:30].to_json(dataset_path, orient="records", lines=True)

    loaded = load_records(dataset_path)

    assert len(loaded) == 30
    assert "bust_size" in loaded.columns
    assert "body_type" in loaded.columns


def test_grouped_cv_keeps_users_in_one_fold() -> None:
    prepared, _ = prepare_records(_records())
    splits = make_group_cv_splits(
        prepared["fit"],
        prepared["user_id"],
        n_splits=5,
    )

    assert len(splits) == 5
    for train_index, validation_index in splits:
        train_users = set(prepared.iloc[train_index]["user_id"])
        validation_users = set(prepared.iloc[validation_index]["user_id"])
        assert train_users.isdisjoint(validation_users)
        assert set(prepared.iloc[validation_index]["fit"]) == {"fit", "large", "small"}


def test_eda_writes_user_level_statistics_and_size_analysis(tmp_path) -> None:
    raw = _records()
    prepared, report = prepare_records(raw)

    result = run_eda(raw, prepared, report, tmp_path)

    assert result["unique_users"] == 30
    assert result["brand_analysis"].startswith("Not available")
    assert set(result["user_level_fit_proportions_95ci"]) == {"fit", "large", "small"}
    assert (tmp_path / "measurement_distributions.png").is_file()
    assert (tmp_path / "fit_by_size_group.csv").is_file()
    missingness = pd.read_csv(tmp_path / "missingness.csv").set_index("column")
    assert "review_text" in missingness.index
    assert missingness.loc["user_id", "missing_count"] == 1
    assert (tmp_path / "prepared_feature_missingness.csv").is_file()
    comparisons = pd.read_csv(tmp_path / "group_comparisons.csv")
    assert set(comparisons["test"]) == {"Kruskal-Wallis"}
    assert comparisons["p_value_bh"].between(0, 1).all()
