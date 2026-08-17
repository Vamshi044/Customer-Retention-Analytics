"""
Regression tests for the analysis pipeline.

    pytest tests/ -v

These tests protect the properties that would silently corrupt a published figure if they
broke. They are deliberately not unit tests of every function: the useful thing to assert about
an analysis is that its *invariants* hold - a churned customer contributes nothing to revenue at
risk, segments partition the active base exactly, the save list never contains a customer who
is not worth contacting - because those are the assumptions the README and the business case
quote numbers against.

Most tests require the pipeline to have been run:

    python src/run_all.py
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import config  # noqa: E402


# --------------------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------------------

def _require(path: Path) -> Path:
    if not path.exists():
        pytest.skip(f"{path.name} not found - run `python src/run_all.py` first")
    return path


@pytest.fixture(scope="module")
def clean() -> pd.DataFrame:
    return pd.read_csv(_require(config.CLEAN_CSV), keep_default_na=False, na_values=[""])


@pytest.fixture(scope="module")
def scored() -> pd.DataFrame:
    return pd.read_csv(_require(config.SCORED_CSV), keep_default_na=False, na_values=[""])


@pytest.fixture(scope="module")
def save_list() -> pd.DataFrame:
    return pd.read_csv(_require(config.SAVE_LIST_CSV))


@pytest.fixture(scope="module")
def metrics() -> dict:
    with open(_require(config.METRICS_JSON), encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------------------
# Raw data contract
# --------------------------------------------------------------------------------------

class TestRawData:
    """If the input changes, every published number changes. Fail loudly instead."""

    def test_raw_file_exists(self):
        assert config.RAW_CSV.exists(), f"Raw data missing at {config.RAW_CSV}"

    def test_raw_shape_matches_contract(self):
        raw = pd.read_csv(config.RAW_CSV, dtype=str, keep_default_na=False)
        assert raw.shape == (config.EXPECTED_RAW_ROWS, config.EXPECTED_RAW_COLUMNS)

    def test_raw_checksum_matches(self):
        digest = hashlib.sha256(config.RAW_CSV.read_bytes()).hexdigest()
        assert digest == config.RAW_SHA256, (
            "Raw data checksum differs from the version the published results were built "
            "on. Re-run the full pipeline before quoting any figure."
        )

    def test_offer_none_is_not_read_as_null(self):
        """The DQ-05 trap: 'None' is a real category, not missing data."""
        naive = pd.read_csv(config.RAW_CSV)
        correct = pd.read_csv(config.RAW_CSV, dtype=str, keep_default_na=False)

        assert naive["Offer"].isna().sum() == 3877, (
            "Expected pandas' default NA handling to swallow 3,877 'None' values - this test "
            "documents the trap, so a change here means the data or pandas behaviour moved."
        )
        assert correct["Offer"].eq("None").sum() == 3877
        assert correct["Offer"].isna().sum() == 0


# --------------------------------------------------------------------------------------
# Cleaning invariants
# --------------------------------------------------------------------------------------

class TestCleanedData:

    def test_no_rows_lost(self, clean):
        assert len(clean) == config.EXPECTED_RAW_ROWS

    def test_customer_id_unique(self, clean):
        assert clean[config.ID_COLUMN].is_unique

    def test_target_is_binary(self, clean):
        assert set(clean["churn_flag"].unique()) <= {0, 1}
        assert clean["churn_flag"].notna().all()

    def test_status_counts(self, clean):
        counts = clean["customer_status"].value_counts().to_dict()
        assert counts == {"Stayed": 4720, "Churned": 1869, "Joined": 454}

    def test_monthly_recurring_revenue_strictly_positive(self, clean):
        """DQ-08: negative monthly charges are repaired, so no customer can carry a
        negative revenue exposure into the risk calculation."""
        assert (clean["monthly_recurring_revenue"] > 0).all()

    def test_negative_charges_were_repaired_and_flagged(self, clean):
        repaired = clean[clean["monthly_charge_repaired"] == 1]
        assert len(repaired) == 120
        assert (repaired["monthly_charge_original"] <= 0).all()
        assert (repaired["effective_monthly_charge"] > 0).all()

    def test_annual_revenue_is_twelve_times_mrr(self, clean):
        expected = (clean["monthly_recurring_revenue"] * config.REVENUE_HORIZON_MONTHS).round(2)
        pd.testing.assert_series_equal(
            clean["annual_revenue"], expected, check_names=False, rtol=1e-9
        )

    def test_structural_nulls_filled_not_imputed(self, clean):
        """A customer without internet must show 'No' for internet add-ons, never a guess."""
        no_internet = clean[clean["internet_service"] == "No"]
        assert len(no_internet) == 1526
        for col in ["online_security", "online_backup", "premium_tech_support"]:
            assert no_internet[col].eq("No").all()
        assert no_internet["internet_type"].eq("No internet service").all()
        assert (no_internet["avg_monthly_gb"] == 0).all()

    def test_no_nulls_in_analytical_columns(self, clean):
        critical = [
            config.ID_COLUMN, "churn_flag", "is_active", "monthly_recurring_revenue",
            "annual_revenue", "tenure_group", "contract", "referral_group",
        ]
        assert clean[critical].isna().sum().sum() == 0


# --------------------------------------------------------------------------------------
# Model integrity
# --------------------------------------------------------------------------------------

class TestModel:

    def test_no_target_leakage_in_features(self):
        """Post-outcome fields must never be model inputs or the model cannot be deployed."""
        features = set(config.MODEL_NUMERIC_FEATURES + config.MODEL_CATEGORICAL_FEATURES)
        for leaked in ["churn_category", "churn_reason", "customer_status", "churn_flag"]:
            assert leaked not in features, f"{leaked} would leak the target"

    def test_cumulative_totals_excluded(self):
        features = set(config.MODEL_NUMERIC_FEATURES + config.MODEL_CATEGORICAL_FEATURES)
        for excluded in ["total_revenue", "total_charges"]:
            assert excluded not in features

    def test_num_referrals_enters_as_a_band_not_a_slope(self):
        """The linear specification produced a spurious `married` odds ratio of 4.83."""
        assert "num_referrals" not in config.MODEL_NUMERIC_FEATURES
        assert "referral_group" in config.MODEL_CATEGORICAL_FEATURES

    def test_every_customer_scored_exactly_once(self, scored):
        assert len(scored) == config.EXPECTED_RAW_ROWS
        assert scored[config.ID_COLUMN].is_unique
        assert scored["churn_probability"].notna().all()

    def test_probabilities_in_range(self, scored):
        assert scored["churn_probability"].between(0, 1).all()

    def test_performance_meets_documented_level(self, metrics):
        model = metrics["model"]
        assert model["roc_auc"] >= 0.85, "ROC-AUC regressed below the documented level"
        assert model["pr_auc"] >= 0.70
        assert 0.0 <= model["brier_score"] <= 0.20, "Calibration regressed"
        assert model["recall_at_050"] >= 0.60
        assert model["precision_at_050"] >= 0.60

    def test_calibration_within_tolerance(self):
        """FR-12: no risk band may drift more than 10 points from observed churn."""
        table = _require(config.TABLES_DIR / "model_calibration.csv")
        calibration = pd.read_csv(table)
        assert calibration["gap"].abs().max() < 0.10

    def test_censored_cohort_excluded_from_training(self, metrics):
        assert metrics["model"]["excluded_censored_customers"] == 454
        assert metrics["model"]["training_population"] == 4720 + 1869

    def test_specification_comparison_is_published(self):
        """The rejected specification must stay visible, not just be described."""
        path = _require(config.TABLES_DIR / "model_specification_comparison.csv")
        frame = pd.read_csv(path)
        assert len(frame) == 2
        rejected = frame[frame["specification"].str.contains("rejected")]
        chosen = frame[frame["specification"].str.contains("chosen")]
        assert len(rejected) == 1 and len(chosen) == 1
        # The artifact: the rejected fit reports an implausible married odds ratio.
        assert rejected["married_yes_odds_ratio"].iloc[0] > 2.0
        assert chosen["married_yes_odds_ratio"].iloc[0] < 2.0
        # And it costs essentially nothing in predictive power to fix it.
        assert abs(rejected["cv_roc_auc"].iloc[0] - chosen["cv_roc_auc"].iloc[0]) < 0.005


# --------------------------------------------------------------------------------------
# Revenue at risk - the definition the project turns on
# --------------------------------------------------------------------------------------

class TestRevenueAtRisk:

    def test_churned_customers_carry_zero_risk(self, scored):
        """Revenue from customers who already left is lost, not at risk."""
        churned = scored[scored["churn_flag"] == 1]
        assert len(churned) == 1869
        assert (churned["expected_revenue_at_risk"] == 0).all()

    def test_risk_equals_probability_times_revenue(self, scored):
        active = scored[scored["is_active"] == 1]
        expected = (active["churn_probability"] * active["annual_revenue"]).round(2)
        assert ((active["expected_revenue_at_risk"] - expected).abs() < 0.01).all()

    def test_risk_never_exceeds_revenue(self, scored):
        """A probability cannot exceed 1, so exposure cannot exceed the revenue itself."""
        assert (scored["expected_revenue_at_risk"] <= scored["annual_revenue"] + 0.01).all()

    def test_total_reconciles_to_metrics(self, scored, metrics):
        active = scored[scored["is_active"] == 1]
        assert abs(
            active["expected_revenue_at_risk"].sum()
            - metrics["revenue_risk"]["expected_revenue_at_risk"]
        ) < 1.0

    def test_forward_and_historical_measures_differ(self, metrics):
        """They must be separate figures; conflating them is the error being corrected."""
        risk = metrics["revenue_risk"]
        assert risk["expected_revenue_at_risk"] != risk["revenue_already_lost_annualised"]
        assert risk["expected_revenue_at_risk"] < risk["revenue_already_lost_annualised"]

    def test_joined_cohort_contribution_is_disclosed(self, metrics):
        risk = metrics["revenue_risk"]
        assert risk["revenue_at_risk_excluding_joined"] < risk["expected_revenue_at_risk"]
        assert abs(
            risk["expected_revenue_at_risk"]
            - risk["revenue_at_risk_excluding_joined"]
            - risk["joined_revenue_at_risk"]
        ) < 1.0


# --------------------------------------------------------------------------------------
# Segmentation
# --------------------------------------------------------------------------------------

class TestSegmentation:

    def test_segments_partition_the_active_base(self, scored):
        active = scored[scored["is_active"] == 1]
        counts = active["risk_value_segment"].value_counts()
        assert counts.sum() == len(active) == 5174
        assert set(counts.index) == {
            "High Risk / High Value", "High Risk / Low Value",
            "Low Risk / High Value", "Low Risk / Low Value",
        }

    def test_churned_excluded_from_segments(self, scored):
        churned = scored[scored["churn_flag"] == 1]
        assert churned["risk_value_segment"].eq("Already churned").all()

    def test_value_split_is_the_active_median(self, scored, metrics):
        active = scored[scored["is_active"] == 1]
        assert abs(
            active["annual_revenue"].median()
            - metrics["revenue_risk"]["value_split_annual_revenue"]
        ) < 0.01

    def test_risk_tier_matches_threshold(self, scored):
        active = scored[scored["is_active"] == 1]
        high = active[active["risk_tier"] == "High Risk"]
        low = active[active["risk_tier"] == "Low Risk"]
        assert (high["churn_probability"] >= config.RISK_THRESHOLD).all()
        assert (low["churn_probability"] < config.RISK_THRESHOLD).all()


# --------------------------------------------------------------------------------------
# Save list
# --------------------------------------------------------------------------------------

class TestSaveList:

    def test_ranks_are_sequential(self, save_list):
        assert save_list["priority_rank"].tolist() == list(range(1, len(save_list) + 1))

    def test_ordered_by_expected_retained_revenue(self, save_list):
        diffs = save_list["expected_retained_revenue"].diff().dropna()
        assert (diffs <= 1e-9).all(), "List must be sorted descending by expected value"

    def test_every_customer_clears_the_contact_cost(self, save_list):
        """FR-06: contacting below this line destroys value."""
        assert (
            save_list["expected_retained_revenue"] > config.cost_per_contacted_customer()
        ).all()

    def test_only_active_customers_are_contacted(self, save_list):
        assert save_list["customer_status"].ne("Churned").all()

    def test_within_capacity(self, save_list):
        assert len(save_list) <= config.annual_contact_capacity()

    def test_expected_retained_is_probability_revenue_and_save_rate(self, save_list):
        expected = (
            save_list["churn_probability"] * save_list["annual_revenue"] * config.SAVE_RATE
        ).round(2)
        assert ((save_list["expected_retained_revenue"] - expected).abs() < 0.01).all()

    def test_list_selects_on_risk_and_value_not_risk_alone(self, save_list, scored):
        """If the list were ranked on probability alone, its average revenue would not
        exceed the base median."""
        active = scored[scored["is_active"] == 1]
        assert save_list["churn_probability"].mean() > active["churn_probability"].mean()
        assert save_list["annual_revenue"].mean() > active["annual_revenue"].median()


# --------------------------------------------------------------------------------------
# Business case
# --------------------------------------------------------------------------------------

class TestBusinessCase:

    def test_cost_arithmetic(self):
        assert config.contact_cost() == pytest.approx(7.50)
        assert config.cost_per_contacted_customer() == pytest.approx(57.50)
        assert config.implementation_cost() == pytest.approx(38_000.0)
        assert config.annual_contact_capacity() == 12_000

    def test_net_benefit_reconciles(self, metrics):
        case = metrics["business_case"]
        assert case["total_cost"] == pytest.approx(
            case["variable_cost"] + case["implementation_cost"], abs=1.0
        )
        assert case["net_benefit"] == pytest.approx(
            case["expected_retained_revenue"] - case["total_cost"], abs=1.0
        )

    def test_payback_derives_from_monthly_operating_net(self, metrics):
        case = metrics["business_case"]
        expected = case["implementation_cost"] / case["monthly_operating_net"]
        assert case["payback_months"] == pytest.approx(expected, abs=0.05)

    def test_break_even_below_planning_assumption(self, metrics):
        """If break-even exceeded the assumption, the programme could not be recommended."""
        case = metrics["business_case"]
        assert 0 < case["break_even_save_rate"] < case["save_rate_assumed"]

    def test_variable_cost_matches_contacts(self, metrics):
        case = metrics["business_case"]
        assert case["variable_cost"] == pytest.approx(
            case["customers_contacted"] * config.cost_per_contacted_customer(), abs=1.0
        )


# --------------------------------------------------------------------------------------
# Database and SQL layer
# --------------------------------------------------------------------------------------

class TestDatabase:

    @staticmethod
    @pytest.fixture(scope="class")
    def conn():
        db = _require(config.DATABASE)
        connection = sqlite3.connect(db)
        yield connection
        connection.close()

    def test_expected_tables_exist(self, conn):
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        tables = {r[0] for r in rows}
        assert {"customers", "zip_population", "customer_scores",
                "retention_save_list"} <= tables

    def test_customers_row_count(self, conn):
        count = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        assert count == config.EXPECTED_RAW_ROWS

    def test_zip_join_resolves(self, conn):
        unmatched = conn.execute(
            "SELECT COUNT(*) FROM customers c "
            "LEFT JOIN zip_population z ON c.zip_code = z.zip_code "
            "WHERE z.zip_code IS NULL"
        ).fetchone()[0]
        assert unmatched == 0

    def test_sql_risk_total_matches_python(self, conn, metrics):
        total = conn.execute(
            "SELECT SUM(expected_revenue_at_risk) FROM customer_scores WHERE is_active = 1"
        ).fetchone()[0]
        assert abs(total - metrics["revenue_risk"]["expected_revenue_at_risk"]) < 1.0

    def test_city_population_is_not_double_counted(self, conn):
        """Regression test for a real bug: joining zip_population to customers and summing
        counts each zip once per resident, inflating population enormously."""
        correct = conn.execute(
            "SELECT SUM(z.population) FROM (SELECT DISTINCT city, zip_code FROM customers) cz "
            "JOIN zip_population z ON cz.zip_code = z.zip_code"
        ).fetchone()[0]
        naive = conn.execute(
            "SELECT SUM(z.population) FROM customers c "
            "JOIN zip_population z ON c.zip_code = z.zip_code"
        ).fetchone()[0]
        assert naive > correct * 2, "Expected the naive join to over-count substantially"


# --------------------------------------------------------------------------------------
# Documentation consistency
# --------------------------------------------------------------------------------------

class TestDocumentationConsistency:
    """The README quotes numbers. This checks it is still quoting the right ones."""

    @staticmethod
    @pytest.fixture(scope="class")
    def readme() -> str:
        return (ROOT / "README.md").read_text(encoding="utf-8")

    def test_headline_figures_appear_in_readme(self, readme, metrics):
        risk = metrics["revenue_risk"]
        case = metrics["business_case"]
        data = metrics["data"]

        expected_strings = [
            f"{data['total_customers']:,}",                        # 7,043
            f"${risk['expected_revenue_at_risk']:,.0f}",           # $968,105
            f"${risk['revenue_already_lost_annualised']:,.0f}",    # $2,188,962
            f"{risk['high_risk_customers']:,}",                    # 663
            f"{risk['save_list_size']:,}",                         # 1,321
            f"${case['net_benefit']:,.0f}",                        # $81,996
        ]
        for value in expected_strings:
            assert value in readme, f"README no longer quotes {value} - regenerate the docs"

    def test_readme_states_payback_and_break_even(self, readme, metrics):
        case = metrics["business_case"]
        assert f"{case['payback_months']:.1f} months" in readme
        assert f"{case['break_even_save_rate'] * 100:.1f}%" in readme

    def test_business_case_document_was_generated(self):
        path = _require(ROOT / "business_analysis" / "business_case.md")
        text = path.read_text(encoding="utf-8")
        assert "Generated by `src/business_case.py`" in text
        assert "Break-even" in text or "break-even" in text


# --------------------------------------------------------------------------------------
# Repository hygiene
# --------------------------------------------------------------------------------------

class TestRepositoryHygiene:

    def test_caches_are_ignored_not_merely_absent(self):
        """Assert caches are gitignored rather than absent on disk.

        An earlier version of this test asserted `__pycache__` did not exist, and could
        never pass: importing `config` at the top of this module creates `src/__pycache__`
        before the assertion runs. What actually matters for repository cleanliness is that
        these paths can never be committed.
        """
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for pattern in ["__pycache__/", ".ipynb_checkpoints/", ".pytest_cache/"]:
            assert pattern in ignore, f"{pattern} must be gitignored"

    def test_no_tracked_cache_or_generated_files(self):
        """If this is a git repository, no cache or generated artefact may be tracked."""
        import subprocess

        try:
            result = subprocess.run(
                ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, timeout=30
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pytest.skip("git unavailable")
        if result.returncode != 0:
            pytest.skip("not a git repository yet")

        tracked = result.stdout.splitlines()
        forbidden = [
            f for f in tracked
            if "__pycache__" in f
            or ".ipynb_checkpoints" in f
            or f.startswith("data/processed/") and not f.endswith(".gitkeep")
            or f.endswith((".pyc", ".db", ".sqlite"))
        ]
        assert not forbidden, f"These must not be tracked: {forbidden}"

    def test_no_obvious_secrets(self):
        suspicious = list(ROOT.rglob(".env")) + list(ROOT.rglob("*.pem")) \
            + list(ROOT.rglob("credentials.json"))
        assert not suspicious, f"Potential secrets present: {suspicious}"

    def test_gitignore_covers_generated_data(self):
        text = (ROOT / ".gitignore").read_text(encoding="utf-8")
        for pattern in ["__pycache__", "data/processed", ".ipynb_checkpoints", ".env"]:
            assert pattern in text

    def test_requirements_lists_only_used_libraries(self):
        text = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        # seaborn was removed once it turned out nothing imported it.
        assert "seaborn" not in text
        for needed in ["pandas", "numpy", "scikit-learn", "statsmodels", "matplotlib"]:
            assert needed in text

    def test_attribution_exists(self):
        text = (ROOT / "ATTRIBUTION.md").read_text(encoding="utf-8")
        assert "NovaTel" in text
        assert "Maven Analytics" in text
