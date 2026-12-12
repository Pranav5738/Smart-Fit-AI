# Data Science: Fit Feedback Experiments

This offline project analyzes whether a Rent the Runway shopper reports an item as
`small`, `fit`, or `large`. It is a fit-feedback classification experiment, **not**
a model of a ground-truth body-to-size label and not the model used by the SmartFit
API. It does not change or replace `train_size_model.py`.

## Dataset and attribution

Use the Rent the Runway file from the original contributor's
[Clothing Fit Dataset for Size Recommendation on Kaggle](https://www.kaggle.com/datasets/rmisra/clothing-fit-dataset-for-size-recommendation).
The Kaggle listing specifies **CC BY 4.0**. Cite Rishabh Misra, Mengting Wan, and
Julian McAuley, “Decomposing Fit Semantics for Product Size Recommendation in
Metric Spaces,” RecSys 2018, and link to the
[dataset source](https://rishabhmisra.github.io/publications/).
Review the source listing and license before downloading or redistributing.

The download requires a Kaggle account. From the `Backend` directory, install
the development dependencies, authenticate the Kaggle CLI through its browser
flow, then download/extract only the Rent the Runway JSON-lines file:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m kaggle auth login
New-Item -ItemType Directory -Force training\data | Out-Null
python -m kaggle datasets download -d rmisra/clothing-fit-dataset-for-size-recommendation `
  -f renttherunway_final_data.json -p training/data --unzip
```

Raw data, generated reports, and trained experiment objects must remain local;
the repository ignores `training/data/` and `training/results/`. The workflow
does not use review text or persist user identifiers in error-case reports.

## Run the workflow

From `Backend`:

```powershell
python training/fit_feedback_workflow.py `
  --data training/data/renttherunway_final_data.json `
  --output-dir training/results
```

Use `--cv-folds`, `--search-iterations`, or `--n-jobs` to adjust the experiments.
The default keeps model execution serial. To explore interactively, launch
Jupyter from `Backend` and open
[`fit_feedback_analysis.ipynb`](./fit_feedback_analysis.ipynb).

## What it produces

- EDA: source and parsed-feature missingness, fit imbalance, and distributions of available
  height, weight, age, and bust-band measurements; IQR outlier flags; and fit
  feedback counts across dataset-size quantiles.
- Statistics: user-level fit proportions with Wilson 95% confidence intervals,
  Spearman correlations, and Kruskal-Wallis comparisons of user-level median
  measurements across each user's modal fit label. The nonparametric test is used
  because measurement distributions need not be normal; epsilon-squared effect
  sizes are reported and p-values are Benjamini-Hochberg adjusted.
- Models: tuned Logistic Regression, Random Forest, and XGBoost. The held-out
  evaluation and inner cross-validation use `StratifiedGroupKFold` grouped by
  `user_id`. Hyperparameter search is confined to the training partition.
- Evaluation: macro F1, balanced accuracy, confusion matrices, log loss,
  multiclass Brier score, top-label expected calibration error, user-cluster
  bootstrap confidence intervals, and metrics by holdout size quantile and
  category. Holdout quantiles are descriptive groups only and do not influence
  model fitting.
- Error review: local CSVs contain non-text item/category/size context, observed
  and predicted fit, and confidence; user IDs and review text are excluded.
- Explainability: the notebook uses SHAP for a tree model's global feature
  importance and a misclassified example.

`StratifiedGroupKFold` requires every fit label to occur in every fold. If the
available data does not meet that requirement, reduce the fold count or obtain
more representative data rather than switching to a row-random split.

## Dataset limitations

The dataset has product `size` and fit feedback, but no brand field and no
ground-truth body size recommendation. Therefore, the workflow reports category
and dataset-size-group behavior; it cannot establish brand-specific size
differences. The dataset's numerical `size` values are the publisher's ordered
catalog-size encoding, not standard apparel labels such as XS or M. Any metrics
are evidence about this dataset and its fit-feedback target only; they do not
validate SmartFit production recommendations or substantiate return-reduction
claims.
