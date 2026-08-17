"""
Stage 4 - Logistic regression churn model and churn-driver interpretation.

WHY LOGISTIC REGRESSION
-----------------------
The business question is not only "who will leave" but "what is associated with leaving,
and by how much". A gradient-boosted tree would very likely score a slightly higher AUC on
this dataset, but it cannot hand a retention manager a sentence like "customers on a
month-to-month contract have N times the odds of churning, holding everything else
constant". Logistic regression produces exactly that, as odds ratios with confidence
intervals, and its predicted probabilities are the calibrated expected values that the
revenue-at-risk calculation depends on. Interpretability and calibration are the binding
requirements here, so the simpler model is the correct model, not a compromise.

The choice is tested rather than asserted: `compare_regularisation()` cross-validates a
penalty grid, and `evaluate()` measures calibration explicitly with a Brier score and a
calibration curve. If the unpenalised fit were materially worse, the log would say so.

THREE DESIGN DECISIONS THAT AFFECT EVERY DOWNSTREAM NUMBER
----------------------------------------------------------
1. Trained on Churned vs Stayed only. The 454 "Joined" customers are censored - they
   signed up inside the observation quarter and could not yet have churned - so scoring
   them as confirmed non-churners would teach the model that very low tenure is safe.
2. No class weighting or resampling. Both improve recall but distort predicted
   probabilities, and those probabilities are multiplied by revenue downstream. A
   miscalibrated probability produces a wrong revenue figure, so the operating point is
   moved with a threshold instead, which leaves the probabilities intact.
3. Customers are scored with out-of-fold predictions. A customer who helped fit the model
   would otherwise receive an optimistically low risk score, quietly understating
   revenue at risk. Every score used downstream is out-of-sample.

Run:  python src/churn_model.py
Out:  data/processed/customer_scores.csv
      outputs/tables/odds_ratios.csv, model_metrics.csv, threshold_sweep.csv, vif.csv
      outputs/figures/roc_curve.png, calibration_curve.png, odds_ratios.png, ...
      outputs/models/logistic_regression_coefficients.csv
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

from config import (
    CATEGORICAL_REFERENCE,
    CLEAN_CSV,
    CV_FOLDS,
    FIGURE_SIZE,
    ID_COLUMN,
    JOINED_STATUS,
    LOGREG_C,
    LOGREG_C_GRID,
    LOGREG_MAX_ITER,
    MATERIAL_EFFECT_BAND,
    MODELS_DIR,
    MODEL_CATEGORICAL_FEATURES,
    MODEL_NUMERIC_FEATURES,
    NUMERIC_INCREMENT_LABEL,
    NUMERIC_OR_INCREMENT,
    PALETTE,
    RANDOM_STATE,
    RISK_THRESHOLD,
    SCORED_CSV,
    SPECIFICATION_TESTS,
    TARGET_COLUMN,
    TEST_SIZE,
    TRAINING_STATUSES,
    VIF_WARN_THRESHOLD,
    ensure_dirs,
)
from utils import banner, get_logger, pct, save_figure, save_table, update_metrics

import matplotlib.pyplot as plt

LOG = get_logger("churn_model")


# --------------------------------------------------------------------------------------
# Design matrix
# --------------------------------------------------------------------------------------

def build_design_matrix(df: pd.DataFrame,
                        columns: list[str] | None = None) -> pd.DataFrame:
    """One-hot encode the categoricals against explicit reference levels.

    `pd.get_dummies(drop_first=True)` would drop whichever level sorts first, which makes
    odds ratios read against an arbitrary baseline. Reference levels are declared in
    config.CATEGORICAL_REFERENCE so every ratio has a deliberate, quotable comparison -
    "versus a month-to-month contract" rather than "versus one year".

    `columns` aligns the result to a previously built matrix. This matters when scoring a
    subset that does not contain every categorical level - the 454 'Joined' customers do
    not, and without alignment the matrix would silently lose columns and the coefficients
    would be applied to the wrong features.
    """
    frames = [df[MODEL_NUMERIC_FEATURES].astype(float).reset_index(drop=True)]

    for col in MODEL_CATEGORICAL_FEATURES:
        reference = CATEGORICAL_REFERENCE[col]
        dummies = pd.get_dummies(df[col], prefix=col, dtype=float).reset_index(drop=True)
        if columns is None and f"{col}_{reference}" not in dummies.columns:
            raise ValueError(
                f"Reference level '{reference}' not found in column '{col}'. "
                f"Observed levels: {sorted(df[col].dropna().unique())}"
            )
        dummies = dummies.drop(columns=[f"{col}_{reference}"], errors="ignore")
        frames.append(dummies)

    design = pd.concat(frames, axis=1)
    design.columns = [c.replace(" ", "_").replace("-", "_") for c in design.columns]

    if columns is not None:
        # Absent levels become all-zero columns, which is the correct encoding: the
        # customer simply does not belong to that level.
        design = design.reindex(columns=columns, fill_value=0.0)
    return design


def check_collinearity(X: pd.DataFrame) -> pd.DataFrame:
    """Report the variance inflation factor for every model column.

    High VIF does not bias predictions, but it inflates coefficient standard errors, which
    is fatal for a model whose purpose is interpretation. This is why the cumulative
    revenue totals and `internet_service` were excluded in config; this function is the
    evidence that the exclusions worked.

    VIF is computed as 1 / (1 - R^2) from regressing each column on the others, using
    lstsq rather than a full OLS fit so perfectly collinear columns degrade gracefully.
    """
    records = []
    values = X.to_numpy(dtype=float)
    for i, name in enumerate(X.columns):
        target = values[:, i]
        others = np.delete(values, i, axis=1)
        others = np.column_stack([np.ones(len(others)), others])
        coef, *_ = np.linalg.lstsq(others, target, rcond=None)
        residual = target - others @ coef
        ss_res = float(residual @ residual)
        ss_tot = float(((target - target.mean()) ** 2).sum())
        r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
        vif = np.inf if r_squared >= 1.0 else 1.0 / (1.0 - r_squared)
        records.append({"feature": name, "vif": round(float(vif), 3)})

    vif_frame = pd.DataFrame(records).sort_values("vif", ascending=False)
    worst = vif_frame.head(5)
    LOG.info("Highest VIF: %s", ", ".join(
        f"{r.feature}={r.vif:.1f}" for r in worst.itertuples()
    ))
    flagged = vif_frame[vif_frame["vif"] > VIF_WARN_THRESHOLD]
    if len(flagged):
        LOG.warning("%d features exceed VIF %.1f - odds ratios for these are less precise",
                    len(flagged), VIF_WARN_THRESHOLD)
    else:
        LOG.info("No feature exceeds VIF %.1f; coefficients are individually interpretable",
                 VIF_WARN_THRESHOLD)
    return vif_frame


# --------------------------------------------------------------------------------------
# Fitting
# --------------------------------------------------------------------------------------

def fit_logit(X: pd.DataFrame, y: pd.Series) -> sm.discrete.discrete_model.BinaryResultsWrapper:
    """Fit an unpenalised maximum-likelihood logistic regression.

    statsmodels is used rather than scikit-learn for the primary fit because it returns
    standard errors, p-values and confidence intervals directly. sklearn always applies
    some L2 penalty, which biases coefficients towards zero and therefore biases the odds
    ratios that are the main deliverable of this stage.
    """
    X_const = sm.add_constant(X, has_constant="add")
    model = sm.Logit(y.to_numpy(dtype=float), X_const.to_numpy(dtype=float))
    try:
        result = model.fit(disp=False, maxiter=200)
    except np.linalg.LinAlgError:
        LOG.warning("Newton solver failed; falling back to BFGS")
        result = model.fit(method="bfgs", disp=False, maxiter=500)
    if not result.mle_retvals.get("converged", True):
        LOG.warning("Logit did not fully converge; retrying with BFGS")
        result = model.fit(method="bfgs", disp=False, maxiter=1000)
    return result


def predict_proba(result, X: pd.DataFrame) -> np.ndarray:
    """Predicted churn probability for a design matrix."""
    X_const = sm.add_constant(X, has_constant="add")
    return np.asarray(result.predict(X_const.to_numpy(dtype=float)), dtype=float)


def compare_specifications(df: pd.DataFrame, y: pd.Series) -> pd.DataFrame:
    """Refit the model with `num_referrals` linear instead of banded, and compare.

    This exists because the linear specification produces a genuinely misleading result.
    Referral behaviour is non-monotonic - churn runs 36.1% at zero referrals, 41.0% at
    1-2, 8.3% at 3-6 and 1.3% at 7+ - and every unmarried customer has exactly zero
    referrals, so the two variables are structurally nested. A single linear slope cannot
    fit that shape, and the misfit is absorbed by `married`, which then reports an odds
    ratio near 4.8 and appears to say marriage quintuples churn odds. The bivariate rates
    say the opposite.

    Regenerating the comparison on every run means the reader can see the rejected
    specification and why it was rejected, rather than taking a comment's word for it.
    """
    records = []
    cv = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)

    for label, add_numeric, drop_categorical in SPECIFICATION_TESTS:
        numeric = MODEL_NUMERIC_FEATURES + [c for c in add_numeric]
        categorical = [c for c in MODEL_CATEGORICAL_FEATURES if c not in drop_categorical]

        frames = [df[numeric].astype(float).reset_index(drop=True)]
        for col in categorical:
            dummies = pd.get_dummies(df[col], prefix=col, dtype=float).reset_index(drop=True)
            dummies = dummies.drop(
                columns=[f"{col}_{CATEGORICAL_REFERENCE[col]}"], errors="ignore"
            )
            frames.append(dummies)
        X = pd.concat(frames, axis=1)
        X.columns = [c.replace(" ", "_").replace("-", "_") for c in X.columns]

        auc = cross_val_score(
            LogisticRegression(C=LOGREG_C, max_iter=LOGREG_MAX_ITER),
            X, y, cv=cv, scoring="roc_auc",
        ).mean()

        fitted = fit_logit(X, y)
        names = ["const"] + list(X.columns)
        odds = pd.Series(np.exp(fitted.params), index=names)
        pvals = pd.Series(fitted.pvalues, index=names)
        married_col = "married_Yes"

        records.append({
            "specification": label,
            "n_features": int(X.shape[1]),
            "cv_roc_auc": round(float(auc), 5),
            "married_yes_odds_ratio": round(float(odds.get(married_col, np.nan)), 3),
            "married_yes_p_value": float(f"{pvals.get(married_col, np.nan):.3g}"),
            "married_yes_interpretation": (
                "implausible - absorbs the misfit of the linear referral term"
                if float(odds.get(married_col, 1)) > 2
                else "no significant independent association once referrals are banded"
            ),
        })
        LOG.info("  %-46s CV AUC %.5f | married_Yes OR %.3f (p=%.3g)",
                 label, auc, odds.get(married_col, np.nan), pvals.get(married_col, np.nan))

    return pd.DataFrame(records)


def compare_regularisation(X: pd.DataFrame, y: pd.Series) -> pd.DataFrame:
    """Cross-validate an L2 penalty grid to test the unpenalised choice.

    If a strongly regularised model predicted much better, using the unpenalised fit for
    interpretation would cost real accuracy and the decision would need revisiting. This
    records the evidence either way instead of assuming.
    """
    cv = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    records = []
    for c in LOGREG_C_GRID:
        model = LogisticRegression(C=c, max_iter=LOGREG_MAX_ITER, solver="lbfgs")
        scores = cross_val_score(model, X, y, cv=cv, scoring="roc_auc")
        records.append({
            "C": c,
            "cv_roc_auc_mean": round(float(scores.mean()), 5),
            "cv_roc_auc_std": round(float(scores.std()), 5),
        })
    frame = pd.DataFrame(records)
    best = frame.loc[frame["cv_roc_auc_mean"].idxmax()]
    chosen = frame.loc[frame["C"] == LOGREG_C].iloc[0]
    gap = float(best["cv_roc_auc_mean"] - chosen["cv_roc_auc_mean"])
    LOG.info("Penalty grid: best AUC %.5f at C=%g; unpenalised C=%g gives %.5f (gap %.5f)",
             best["cv_roc_auc_mean"], best["C"], LOGREG_C, chosen["cv_roc_auc_mean"], gap)
    if gap > 0.005:
        LOG.warning("Regularisation would improve AUC by %.4f - revisit the choice", gap)
    else:
        LOG.info("Unpenalised fit is within 0.005 AUC of the best penalty; "
                 "interpretability is free")
    return frame


# --------------------------------------------------------------------------------------
# Evaluation
# --------------------------------------------------------------------------------------

def evaluate(y_true: np.ndarray, proba: np.ndarray, threshold: float,
             label: str) -> dict[str, float]:
    """Compute the full metric set at a given decision threshold."""
    pred = (proba >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
    metrics = {
        "label": label,
        "threshold": round(float(threshold), 4),
        "n": int(len(y_true)),
        "churn_rate": round(float(y_true.mean()), 4),
        "accuracy": round(float(accuracy_score(y_true, pred)), 4),
        "precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, proba)), 4),
        "pr_auc": round(float(average_precision_score(y_true, proba)), 4),
        # Calibration matters as much as discrimination here: the probabilities are used
        # as expected values against revenue, not just to rank customers.
        "brier": round(float(brier_score_loss(y_true, proba)), 4),
        "log_loss": round(float(log_loss(y_true, proba)), 4),
        "true_negatives": int(tn),
        "false_positives": int(fp),
        "false_negatives": int(fn),
        "true_positives": int(tp),
    }
    return metrics


def threshold_sweep(y_true: np.ndarray, proba: np.ndarray) -> pd.DataFrame:
    """Precision / recall / F1 across candidate thresholds.

    The retention team's operating point is a business decision, not a statistical one:
    a lower threshold contacts more customers and catches more churners at the cost of
    wasted incentives. This table is the evidence for that conversation.
    """
    records = []
    for threshold in np.round(np.arange(0.10, 0.91, 0.05), 2):
        pred = (proba >= threshold).astype(int)
        records.append({
            "threshold": float(threshold),
            "flagged_customers": int(pred.sum()),
            "flagged_pct": round(float(pred.mean()), 4),
            "precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
        })
    return pd.DataFrame(records)


def calibration_table(y_true: np.ndarray, proba: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Predicted vs observed churn rate by probability decile."""
    frame = pd.DataFrame({"y": y_true, "p": proba})
    frame["bucket"] = pd.qcut(frame["p"], q=bins, duplicates="drop")
    grouped = frame.groupby("bucket", observed=True).agg(
        customers=("y", "size"),
        mean_predicted=("p", "mean"),
        observed_churn_rate=("y", "mean"),
    ).reset_index()
    grouped["bucket"] = grouped["bucket"].astype(str)
    grouped["gap"] = (grouped["observed_churn_rate"] - grouped["mean_predicted"]).round(4)
    grouped["mean_predicted"] = grouped["mean_predicted"].round(4)
    grouped["observed_churn_rate"] = grouped["observed_churn_rate"].round(4)
    return grouped


# --------------------------------------------------------------------------------------
# Odds ratios
# --------------------------------------------------------------------------------------

def odds_ratio_table(result, X: pd.DataFrame) -> pd.DataFrame:
    """Convert coefficients into interpretable odds ratios with confidence intervals.

    Odds Ratio = exp(coefficient).

      OR > 1  the feature is associated with HIGHER churn odds
      OR < 1  the feature is associated with LOWER churn odds
      OR ~ 1  no material association once the other features are held constant

    For a numeric feature the ratio is per one-unit increase (one month of tenure, one
    dollar of monthly charge). For a categorical dummy it is versus that column's declared
    reference level. Language is deliberately associational: this is an observational
    snapshot with no randomised intervention, so nothing here establishes causation.
    """
    names = ["const"] + list(X.columns)
    params = pd.Series(result.params, index=names)
    std_err = pd.Series(result.bse, index=names)
    pvalues = pd.Series(result.pvalues, index=names)
    conf = pd.DataFrame(result.conf_int(), index=names, columns=["ci_low", "ci_high"])

    frame = pd.DataFrame({
        "feature": names,
        "coefficient": params.values,
        "std_error": std_err.values,
        "p_value": pvalues.values,
        "odds_ratio": np.exp(params.values),
        "or_ci_low": np.exp(conf["ci_low"].values),
        "or_ci_high": np.exp(conf["ci_high"].values),
    })
    frame = frame[frame["feature"] != "const"].copy()

    frame["feature_type"] = np.where(
        frame["feature"].isin(MODEL_NUMERIC_FEATURES), "numeric", "categorical"
    )
    frame["comparison"] = frame.apply(_describe_comparison, axis=1)

    # Rescale numeric odds ratios onto a business-meaningful increment. A per-unit ratio is
    # correct but can mislead: tenure at 0.961 per month reads as negligible next to a
    # contract dummy at 0.075, when over a year it is one of the strongest effects present.
    increments = frame["feature"].map(NUMERIC_OR_INCREMENT).fillna(1.0).astype(float)
    frame["increment"] = increments
    frame["odds_ratio_scaled"] = (frame["odds_ratio"] ** increments)
    frame["or_scaled_ci_low"] = (frame["or_ci_low"] ** increments)
    frame["or_scaled_ci_high"] = (frame["or_ci_high"] ** increments)

    low, high = MATERIAL_EFFECT_BAND
    frame["direction"] = np.where(
        frame["odds_ratio_scaled"] > high, "Increases churn odds",
        np.where(frame["odds_ratio_scaled"] < low, "Reduces churn odds", "No material effect"),
    )
    frame["significant_at_05"] = frame["p_value"] < 0.05
    # Percentage change in odds on the reported increment: the form a business reader acts on.
    frame["pct_change_in_odds"] = ((frame["odds_ratio_scaled"] - 1) * 100).round(1)

    for col in ["coefficient", "std_error", "odds_ratio", "or_ci_low", "or_ci_high",
                "odds_ratio_scaled", "or_scaled_ci_low", "or_scaled_ci_high"]:
        frame[col] = frame[col].round(4)
    frame["p_value"] = frame["p_value"].apply(lambda v: float(f"{v:.3g}"))

    # Rank by distance from 1 on the log scale of the SCALED ratio, so a protective ratio
    # of 0.4 counts exactly as strongly as a risk-increasing 2.5, and numeric features are
    # ranked on a comparable footing with categorical ones.
    frame["effect_strength"] = np.abs(np.log(frame["odds_ratio_scaled"])).round(4)
    return frame.sort_values("effect_strength", ascending=False).reset_index(drop=True)


def _describe_comparison(row: pd.Series) -> str:
    """Human-readable statement of what each odds ratio is measured against."""
    feature = row["feature"]
    if feature in MODEL_NUMERIC_FEATURES:
        return NUMERIC_INCREMENT_LABEL.get(feature, "per 1-unit increase")
    for col in MODEL_CATEGORICAL_FEATURES:
        prefix = col.replace(" ", "_").replace("-", "_") + "_"
        if feature.startswith(prefix):
            level = feature[len(prefix):].replace("_", " ")
            return f"'{level}' vs '{CATEGORICAL_REFERENCE[col]}'"
    return ""


# --------------------------------------------------------------------------------------
# Figures
# --------------------------------------------------------------------------------------

def plot_roc(y_true: np.ndarray, proba: np.ndarray, auc: float) -> None:
    fpr, tpr, _ = roc_curve(y_true, proba)
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(fpr, tpr, color=PALETTE[0], lw=2, label=f"Logistic regression (AUC = {auc:.3f})")
    ax.plot([0, 1], [0, 1], "--", color="grey", lw=1, label="Random (AUC = 0.500)")
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_title("ROC curve - churn model on hold-out test set")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.3)
    save_figure(fig, "model_roc_curve")


def plot_precision_recall(y_true: np.ndarray, proba: np.ndarray, ap: float) -> None:
    precision, recall, _ = precision_recall_curve(y_true, proba)
    baseline = float(y_true.mean())
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot(recall, precision, color=PALETTE[1], lw=2, label=f"Model (PR-AUC = {ap:.3f})")
    ax.axhline(baseline, ls="--", color="grey", lw=1,
               label=f"Base churn rate ({baseline:.1%})")
    ax.set_xlabel("Recall - share of churners identified")
    ax.set_ylabel("Precision - share of flagged customers who churn")
    ax.set_title("Precision-recall curve - the retention team's real trade-off")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.3)
    save_figure(fig, "model_precision_recall")


def plot_calibration(table: pd.DataFrame, brier: float) -> None:
    """Predicted vs observed churn: the check that makes revenue-at-risk trustworthy."""
    fig, ax = plt.subplots(figsize=(7, 6))
    ax.plot([0, 1], [0, 1], "--", color="grey", lw=1, label="Perfect calibration")
    ax.plot(table["mean_predicted"], table["observed_churn_rate"], "o-",
            color=PALETTE[2], lw=2, ms=7, label=f"Model (Brier = {brier:.4f})")
    ax.set_xlabel("Mean predicted churn probability")
    ax.set_ylabel("Observed churn rate")
    ax.set_title("Calibration by probability decile\n"
                 "Probabilities are multiplied by revenue, so this must hold")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    save_figure(fig, "model_calibration_curve")


def plot_confusion(metrics: dict[str, float]) -> None:
    matrix = np.array([[metrics["true_negatives"], metrics["false_positives"]],
                       [metrics["false_negatives"], metrics["true_positives"]]])
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    im = ax.imshow(matrix, cmap="Blues")
    labels = [["True negative", "False positive"], ["False negative", "True positive"]]
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{labels[i][j]}\n{matrix[i, j]:,}", ha="center", va="center",
                    color="white" if matrix[i, j] > matrix.max() / 2 else "black",
                    fontsize=11)
    ax.set_xticks([0, 1], ["Predicted retained", "Predicted churn"])
    ax.set_yticks([0, 1], ["Actually retained", "Actually churned"])
    ax.set_title(f"Confusion matrix at threshold {metrics['threshold']:.2f}\n"
                 f"Precision {metrics['precision']:.1%} | Recall {metrics['recall']:.1%}")
    fig.colorbar(im, ax=ax, shrink=0.8)
    save_figure(fig, "model_confusion_matrix")


def plot_odds_ratios(table: pd.DataFrame, top_n: int = 18) -> None:
    """Forest plot of the strongest drivers with their confidence intervals."""
    subset = table[table["significant_at_05"]].head(top_n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(11, max(6, 0.42 * len(subset))))

    colors = [PALETTE[1] if o > 1 else PALETTE[2] for o in subset["odds_ratio_scaled"]]
    y_pos = np.arange(len(subset))
    ax.errorbar(
        subset["odds_ratio_scaled"], y_pos,
        xerr=[subset["odds_ratio_scaled"] - subset["or_scaled_ci_low"],
              subset["or_scaled_ci_high"] - subset["odds_ratio_scaled"]],
        fmt="none", ecolor="grey", elinewidth=1.2, capsize=3,
    )
    ax.scatter(subset["odds_ratio_scaled"], y_pos, color=colors, s=60, zorder=3)
    ax.axvline(1.0, color="black", lw=1, ls="--")
    ax.set_yticks(y_pos, [
        f"{f}  ({c})" for f, c in zip(subset["feature"], subset["comparison"])
    ], fontsize=8.5)
    ax.set_xscale("log")
    ax.set_xlabel("Odds ratio (log scale) - right of the dashed line means higher churn odds")
    ax.set_title("Churn drivers: odds ratios with 95% confidence intervals\n"
                 "Statistically significant features only (p < 0.05)")
    ax.grid(alpha=0.3, axis="x")
    save_figure(fig, "model_odds_ratios")


def plot_threshold_sweep(sweep: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=FIGURE_SIZE)
    ax.plot(sweep["threshold"], sweep["precision"], "o-", color=PALETTE[0], label="Precision")
    ax.plot(sweep["threshold"], sweep["recall"], "s-", color=PALETTE[1], label="Recall")
    ax.plot(sweep["threshold"], sweep["f1"], "^-", color=PALETTE[2], label="F1")
    best = sweep.loc[sweep["f1"].idxmax()]
    ax.axvline(best["threshold"], ls="--", color="grey",
               label=f"F1-optimal threshold = {best['threshold']:.2f}")
    ax.set_xlabel("Decision threshold on predicted churn probability")
    ax.set_ylabel("Score")
    ax.set_title("Choosing the operating point is a business decision, not a default")
    ax.legend()
    ax.grid(alpha=0.3)
    save_figure(fig, "model_threshold_sweep")


# --------------------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------------------

def out_of_fold_scores(X: pd.DataFrame, y: pd.Series) -> np.ndarray:
    """Out-of-fold churn probabilities for every training-eligible customer.

    Each customer is scored by a model that never saw them. Using in-sample predictions
    would give every training customer an optimistically low risk score and understate
    revenue at risk across the whole base.
    """
    oof = np.zeros(len(X), dtype=float)
    cv = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    for fold, (train_idx, test_idx) in enumerate(cv.split(X, y), start=1):
        result = fit_logit(X.iloc[train_idx], y.iloc[train_idx])
        oof[test_idx] = predict_proba(result, X.iloc[test_idx])
        LOG.info("  fold %d/%d scored %d customers", fold, CV_FOLDS, len(test_idx))
    return oof


# --------------------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------------------

def main() -> pd.DataFrame:
    ensure_dirs()
    banner(LOG, "Stage 4 - Logistic regression churn model")

    df = pd.read_csv(CLEAN_CSV, keep_default_na=False, na_values=[""])

    # ---- Population split ------------------------------------------------------------
    exposed = df[df["customer_status"].isin(TRAINING_STATUSES)].reset_index(drop=True)
    joined = df[df["customer_status"] == JOINED_STATUS].reset_index(drop=True)
    LOG.info("Model population: %s exposed customers (%s churned, %.2f%%); "
             "%s censored 'Joined' customers held out of training",
             f"{len(exposed):,}", f"{int(exposed[TARGET_COLUMN].sum()):,}",
             exposed[TARGET_COLUMN].mean() * 100, f"{len(joined):,}")

    X_all = build_design_matrix(exposed)
    y_all = exposed[TARGET_COLUMN].astype(int)
    LOG.info("Design matrix: %d features from %d numeric + %d categorical columns",
             X_all.shape[1], len(MODEL_NUMERIC_FEATURES), len(MODEL_CATEGORICAL_FEATURES))

    vif = check_collinearity(X_all)
    save_table(vif, "model_vif")

    # ---- Specification check ---------------------------------------------------------
    LOG.info("Comparing feature specifications for referral behaviour")
    spec_frame = compare_specifications(exposed, y_all)
    save_table(spec_frame, "model_specification_comparison")

    # ---- Regularisation check --------------------------------------------------------
    reg_frame = compare_regularisation(X_all, y_all)
    save_table(reg_frame, "model_regularisation_comparison")

    # ---- Hold-out evaluation ---------------------------------------------------------
    X_train, X_test, y_train, y_test = train_test_split(
        X_all, y_all, test_size=TEST_SIZE, random_state=RANDOM_STATE, stratify=y_all
    )
    LOG.info("Hold-out split: %s train / %s test (stratified)",
             f"{len(X_train):,}", f"{len(X_test):,}")

    fitted = fit_logit(X_train, y_train)
    test_proba = predict_proba(fitted, X_test)
    y_test_np = y_test.to_numpy()

    default_metrics = evaluate(y_test_np, test_proba, RISK_THRESHOLD, "hold-out @ 0.50")
    sweep = threshold_sweep(y_test_np, test_proba)
    best_f1 = sweep.loc[sweep["f1"].idxmax()]
    f1_metrics = evaluate(y_test_np, test_proba, float(best_f1["threshold"]),
                          f"hold-out @ F1-optimal {best_f1['threshold']:.2f}")

    LOG.info("Hold-out ROC-AUC %.4f | PR-AUC %.4f | Brier %.4f",
             default_metrics["roc_auc"], default_metrics["pr_auc"], default_metrics["brier"])
    LOG.info("At 0.50: precision %s, recall %s, F1 %s",
             pct(default_metrics["precision"]), pct(default_metrics["recall"]),
             pct(default_metrics["f1"]))
    LOG.info("At %.2f: precision %s, recall %s, F1 %s (F1-optimal)",
             f1_metrics["threshold"], pct(f1_metrics["precision"]),
             pct(f1_metrics["recall"]), pct(f1_metrics["f1"]))

    calibration = calibration_table(y_test_np, test_proba)
    save_table(pd.DataFrame([default_metrics, f1_metrics]), "model_metrics")
    save_table(sweep, "model_threshold_sweep")
    save_table(calibration, "model_calibration")

    plot_roc(y_test_np, test_proba, default_metrics["roc_auc"])
    plot_precision_recall(y_test_np, test_proba, default_metrics["pr_auc"])
    plot_calibration(calibration, default_metrics["brier"])
    plot_confusion(default_metrics)
    plot_threshold_sweep(sweep)

    # ---- Final model on the full exposed population ----------------------------------
    final = fit_logit(X_all, y_all)
    odds = odds_ratio_table(final, X_all)
    save_table(odds, "odds_ratios")
    plot_odds_ratios(odds)

    coefficients = odds[["feature", "coefficient", "std_error", "p_value", "odds_ratio",
                         "or_ci_low", "or_ci_high", "odds_ratio_scaled", "comparison"]].copy()
    coefficients.loc[len(coefficients)] = {
        "feature": "const", "coefficient": round(float(final.params[0]), 4),
        "std_error": round(float(final.bse[0]), 4),
        "p_value": float(f"{final.pvalues[0]:.3g}"), "odds_ratio": np.nan,
        "or_ci_low": np.nan, "or_ci_high": np.nan, "odds_ratio_scaled": np.nan,
        "comparison": "intercept",
    }
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    coefficients.to_csv(MODELS_DIR / "logistic_regression_coefficients.csv", index=False)

    top_drivers = odds[odds["significant_at_05"]].head(8)
    LOG.info("Strongest significant drivers:")
    for row in top_drivers.itertuples():
        LOG.info("  %-42s OR %6.3f  [%.3f, %.3f]  %s",
                 f"{row.feature} ({row.comparison})", row.odds_ratio,
                 row.or_ci_low, row.or_ci_high, row.direction)

    # ---- Score every customer --------------------------------------------------------
    LOG.info("Generating out-of-fold scores for the exposed population")
    oof = out_of_fold_scores(X_all, y_all)
    oof_auc = float(roc_auc_score(y_all, oof))
    LOG.info("Out-of-fold ROC-AUC across all %s exposed customers: %.4f",
             f"{len(X_all):,}", oof_auc)

    scored_exposed = exposed[[ID_COLUMN]].copy()
    scored_exposed["churn_probability"] = np.round(oof, 6)
    scored_exposed["score_basis"] = "out_of_fold"

    scores = [scored_exposed]
    if len(joined):
        # Joined customers were never in training, so the final model's prediction is
        # already out-of-sample for them. It is flagged as an extrapolation because their
        # tenure sits below the range the model was fitted on.
        joined_proba = predict_proba(
            final, build_design_matrix(joined, columns=list(X_all.columns))
        )
        scored_joined = joined[[ID_COLUMN]].copy()
        scored_joined["churn_probability"] = np.round(joined_proba, 6)
        scored_joined["score_basis"] = "extrapolated_new_customer"
        scores.append(scored_joined)
        LOG.info("Scored %s 'Joined' customers by extrapolation (mean probability %.3f)",
                 f"{len(joined):,}", float(joined_proba.mean()))

    all_scores = pd.concat(scores, ignore_index=True)
    assert len(all_scores) == len(df), "every customer must receive exactly one score"
    assert all_scores[ID_COLUMN].is_unique, "scores must be unique per customer"
    assert all_scores["churn_probability"].between(0, 1).all(), "probabilities out of range"

    all_scores.to_csv(SCORED_CSV, index=False)
    LOG.info("Wrote %s scores to %s", f"{len(all_scores):,}", SCORED_CSV.name)

    update_metrics("model", {
        "model_type": "Logistic regression (unpenalised MLE, statsmodels)",
        "training_population": int(len(exposed)),
        "training_churn_rate": round(float(y_all.mean()), 4),
        "excluded_censored_customers": int(len(joined)),
        "n_features": int(X_all.shape[1]),
        "test_size": TEST_SIZE,
        "random_state": RANDOM_STATE,
        "holdout_n": int(len(X_test)),
        "roc_auc": default_metrics["roc_auc"],
        "pr_auc": default_metrics["pr_auc"],
        "brier_score": default_metrics["brier"],
        "log_loss": default_metrics["log_loss"],
        "accuracy_at_050": default_metrics["accuracy"],
        "precision_at_050": default_metrics["precision"],
        "recall_at_050": default_metrics["recall"],
        "f1_at_050": default_metrics["f1"],
        "true_positives_at_050": default_metrics["true_positives"],
        "false_positives_at_050": default_metrics["false_positives"],
        "false_negatives_at_050": default_metrics["false_negatives"],
        "true_negatives_at_050": default_metrics["true_negatives"],
        "f1_optimal_threshold": float(best_f1["threshold"]),
        "precision_at_f1_optimal": f1_metrics["precision"],
        "recall_at_f1_optimal": f1_metrics["recall"],
        "f1_at_f1_optimal": f1_metrics["f1"],
        "out_of_fold_roc_auc": round(oof_auc, 4),
        "max_vif": round(float(vif["vif"].max()), 3),
        "features_above_vif_threshold": int((vif["vif"] > VIF_WARN_THRESHOLD).sum()),
        "best_cv_auc_any_penalty": float(reg_frame["cv_roc_auc_mean"].max()),
        "cv_auc_unpenalised": float(
            reg_frame.loc[reg_frame["C"] == LOGREG_C, "cv_roc_auc_mean"].iloc[0]
        ),
        "significant_drivers": int(odds["significant_at_05"].sum()),
    })

    return all_scores


if __name__ == "__main__":
    main()
