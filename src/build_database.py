"""
Stage 2 - Load the analytical dataset into SQLite.

SQLite is a deliberate choice. The SQL in this project is real, runnable SQL that a
reviewer can execute with nothing installed beyond the Python standard library, which
matters more for a portfolio project than demonstrating one vendor's dialect. Every query
is written in standard SQL - CTEs, window functions, CASE, aggregates, joins - and runs
unchanged on PostgreSQL or SQL Server apart from minor function-name differences noted in
sql/README.md.

Tables created:
    customers        one row per customer, cleaned and feature-engineered
    zip_population   population lookup, joined on zip_code for geographic analysis

The scoring stages later add `customer_scores` and `retention_save_list` to the same
database, which is what lets the retention SQL join model output to customer attributes.

Run:  python src/build_database.py
Out:  data/processed/novatel.db
"""

from __future__ import annotations

import sqlite3

import pandas as pd

from config import (
    CLEAN_CSV,
    DATABASE,
    EXPECTED_RAW_ROWS,
    RAW_ZIP_CSV,
    ensure_dirs,
)
from utils import banner, get_logger

LOG = get_logger("build_database")

# Explicit types for the columns the SQL layer relies on. Anything not listed is loaded
# with an inferred affinity; listing the analytical columns keeps the contract visible and
# lets SQLite enforce NOT NULL where the business genuinely requires a value.
COLUMN_TYPES: dict[str, str] = {
    "customer_id": "TEXT    NOT NULL PRIMARY KEY",
    "gender": "TEXT    NOT NULL",
    "age": "INTEGER NOT NULL",
    "married": "TEXT    NOT NULL",
    "num_dependents": "INTEGER NOT NULL",
    "city": "TEXT    NOT NULL",
    "zip_code": "INTEGER NOT NULL",
    "latitude": "REAL    NOT NULL",
    "longitude": "REAL    NOT NULL",
    "num_referrals": "INTEGER NOT NULL",
    "tenure_months": "INTEGER NOT NULL",
    "offer": "TEXT    NOT NULL",
    "phone_service": "TEXT    NOT NULL",
    "avg_monthly_long_distance": "REAL    NOT NULL",
    "multiple_lines": "TEXT    NOT NULL",
    "internet_service": "TEXT    NOT NULL",
    "internet_type": "TEXT    NOT NULL",
    "avg_monthly_gb": "REAL    NOT NULL",
    "online_security": "TEXT    NOT NULL",
    "online_backup": "TEXT    NOT NULL",
    "device_protection": "TEXT    NOT NULL",
    "premium_tech_support": "TEXT    NOT NULL",
    "streaming_tv": "TEXT    NOT NULL",
    "streaming_movies": "TEXT    NOT NULL",
    "streaming_music": "TEXT    NOT NULL",
    "unlimited_data": "TEXT    NOT NULL",
    "contract": "TEXT    NOT NULL",
    "paperless_billing": "TEXT    NOT NULL",
    "payment_method": "TEXT    NOT NULL",
    "monthly_charge": "REAL    NOT NULL",
    "total_charges": "REAL    NOT NULL",
    "total_refunds": "REAL    NOT NULL",
    "total_extra_data_charges": "REAL    NOT NULL",
    "total_long_distance_charges": "REAL    NOT NULL",
    "total_revenue": "REAL    NOT NULL",
    "customer_status": "TEXT    NOT NULL",
    "churn_category": "TEXT    NOT NULL",
    "churn_reason": "TEXT    NOT NULL",
    "churn_flag": "INTEGER NOT NULL CHECK (churn_flag IN (0, 1))",
    "is_active": "INTEGER NOT NULL CHECK (is_active IN (0, 1))",
    "monthly_charge_repaired": "INTEGER NOT NULL",
    "monthly_charge_original": "REAL    NOT NULL",
    "effective_monthly_charge": "REAL    NOT NULL",
    "monthly_recurring_revenue": "REAL    NOT NULL",
    "annual_revenue": "REAL    NOT NULL",
    "tenure_group": "TEXT    NOT NULL",
    "revenue_band": "TEXT    NOT NULL",
    "age_group": "TEXT    NOT NULL",
    "referral_group": "TEXT    NOT NULL",
    "addon_services": "INTEGER NOT NULL",
    "has_support_addons": "TEXT    NOT NULL",
    "has_internet": "TEXT    NOT NULL",
}

INDEXES = [
    "CREATE INDEX idx_cust_contract  ON customers (contract)",
    "CREATE INDEX idx_cust_churn     ON customers (churn_flag)",
    "CREATE INDEX idx_cust_active    ON customers (is_active)",
    "CREATE INDEX idx_cust_tenure_gp ON customers (tenure_group)",
    "CREATE INDEX idx_cust_zip       ON customers (zip_code)",
]


def connect() -> sqlite3.Connection:
    """Open the project database with foreign keys enforced."""
    conn = sqlite3.connect(DATABASE)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def write_table(df: pd.DataFrame, table: str, conn: sqlite3.Connection) -> None:
    """Replace a table with the contents of `df`. Used by the scoring stages."""
    df.to_sql(table, conn, if_exists="replace", index=False)
    conn.commit()
    LOG.info("Table '%-22s' %s rows x %s columns", table + "'", f"{len(df):,}", df.shape[1])


def build_customers_ddl(columns: list[str]) -> str:
    """Compose the CREATE TABLE statement for the columns actually present."""
    defs = [f"    {col:<28} {COLUMN_TYPES[col]}" for col in columns]
    return (
        "DROP TABLE IF EXISTS customers;\n"
        "CREATE TABLE customers (\n" + ",\n".join(defs) + "\n);"
    )


def load_customers(conn: sqlite3.Connection) -> int:
    """Create and populate the customers table from the cleaned CSV."""
    if not CLEAN_CSV.exists():
        raise FileNotFoundError(
            f"{CLEAN_CSV} not found. Run `python src/data_quality.py` first."
        )

    df = pd.read_csv(CLEAN_CSV, keep_default_na=False, na_values=[""])

    missing = [c for c in COLUMN_TYPES if c not in df.columns]
    if missing:
        raise ValueError(f"Cleaned dataset is missing columns required by the schema: {missing}")

    columns = list(COLUMN_TYPES)
    conn.executescript(build_customers_ddl(columns))

    placeholders = ", ".join("?" * len(columns))
    conn.executemany(
        f"INSERT INTO customers VALUES ({placeholders})",
        df[columns].itertuples(index=False, name=None),
    )
    for statement in INDEXES:
        conn.execute(statement)
    conn.commit()
    return len(df)


def load_zip_population(conn: sqlite3.Connection) -> int:
    """Load the zip-code population lookup used by the geographic queries."""
    if not RAW_ZIP_CSV.exists():
        LOG.warning("Zip population file missing at %s; skipping lookup table", RAW_ZIP_CSV)
        return 0

    zips = pd.read_csv(RAW_ZIP_CSV).rename(
        columns={"Zip Code": "zip_code", "Population": "population"}
    )
    conn.executescript(
        "DROP TABLE IF EXISTS zip_population;\n"
        "CREATE TABLE zip_population (\n"
        "    zip_code   INTEGER NOT NULL PRIMARY KEY,\n"
        "    population INTEGER NOT NULL\n"
        ");"
    )
    conn.executemany(
        "INSERT INTO zip_population VALUES (?, ?)",
        zips[["zip_code", "population"]].itertuples(index=False, name=None),
    )
    conn.commit()
    return len(zips)


def main() -> None:
    ensure_dirs()
    banner(LOG, "Stage 2 - Build SQLite database")

    with connect() as conn:
        n_customers = load_customers(conn)
        n_zips = load_zip_population(conn)

        loaded = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        churned = conn.execute("SELECT SUM(churn_flag) FROM customers").fetchone()[0]
        arr = conn.execute(
            "SELECT ROUND(SUM(annual_revenue), 2) FROM customers WHERE is_active = 1"
        ).fetchone()[0]

        LOG.info("Table 'customers'      %s rows (%s churned)", f"{loaded:,}", f"{churned:,}")
        LOG.info("Table 'zip_population' %s rows", f"{n_zips:,}")
        LOG.info("Active annualised revenue in database: $%s", f"{arr:,.2f}")

        if loaded != EXPECTED_RAW_ROWS:
            raise ValueError(
                f"Loaded {loaded} rows but expected {EXPECTED_RAW_ROWS}; load is incomplete."
            )
        if n_customers != loaded:
            raise ValueError("Row count mismatch between source frame and loaded table.")

        # Verify the join the geographic queries depend on actually resolves.
        unmatched = conn.execute(
            "SELECT COUNT(*) FROM customers c "
            "LEFT JOIN zip_population z ON c.zip_code = z.zip_code "
            "WHERE z.zip_code IS NULL"
        ).fetchone()[0]
        if unmatched:
            LOG.warning("%s customers have no zip-population match", f"{unmatched:,}")
        else:
            LOG.info("All customers resolve against the zip-population lookup")

    LOG.info("Database ready at %s", DATABASE.name)


if __name__ == "__main__":
    main()
