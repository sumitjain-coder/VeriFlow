"""
DATABASE SETUP
---------------
This creates the single shared "db" object that our models.py file
and app.py will both use. Keeping this separate avoids a common
Flask/SQLAlchemy tangle called "circular imports."
"""

import logging

from flask_migrate import Migrate, stamp, upgrade
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

db = SQLAlchemy()
migrate = Migrate()
BASELINE = "0001"
BASELINE_TABLES = ("repositories", "pull_requests", "reviews", "review_findings",
                   "users", "user_repo_access", "login_attempts", "review_jobs")
log = logging.getLogger("veriflow.database")


def database_url(raw):
    """
    Hosting platforms often hand out "mysql://..." with no charset. For MySQL,
    use the PyMySQL driver and always talk utf8mb4, so emoji survive.
    """
    if not raw:
        return raw
    url = make_url(raw)
    if url.get_backend_name() != "mysql":
        return url
    if url.drivername == "mysql":
        url = url.set(drivername="mysql+pymysql")
    return url.update_query_dict({"charset": "utf8mb4"})


# Only for databases created before migrations existed. New schema changes go in migrations/.
SCHEMA_UPGRADES = [
    ("reviews", "scope_json", "TEXT NULL"),                  # 7a
    ("reviews", "impact_json", "TEXT NULL"),                 # 7b
    ("repositories", "github_repo_id", "BIGINT NULL"),       # 8b
    ("repositories", "archived_at", "DATETIME NULL"),        # 8b
    ("pull_requests", "state", "VARCHAR(20) NULL"),          # 8b
    ("review_jobs", "github_repo_id", "BIGINT NULL"),        # 8b
    ("users", "github_id", "BIGINT NULL"),                   # 10
    ("users", "github_login", "VARCHAR(255) NULL"),          # 10
    ("users", "avatar_url", "VARCHAR(500) NULL"),            # 10
]
UNIQUE_INDEXES = [("repositories", "uq_repositories_github_repo_id", "github_repo_id"),
                  ("users", "uq_users_github_id", "github_id")]


def upgrade_database():
    """
    Runs at startup, inside an app context. A database from before migrations is
    brought to the baseline once and marked as such; then pending migrations run.
    """
    tables = inspect(db.engine).get_table_names()
    if "repositories" in tables and "alembic_version" not in tables:
        db.metadata.create_all(db.engine, tables=[db.metadata.tables[name] for name in BASELINE_TABLES])
        _upgrade_legacy_schema()
        stamp(revision=BASELINE)
        log.info("existing database adopted at migration %s", BASELINE)
    upgrade()


def _upgrade_legacy_schema():
    for table, column, definition in SCHEMA_UPGRADES:
        existing = {col["name"] for col in inspect(db.engine).get_columns(table)}
        if column not in existing:
            with db.engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {definition}"))
            log.info("database updated: added column %s.%s", table, column)

    for table, index_name, column in UNIQUE_INDEXES:
        inspector = inspect(db.engine)
        indexed = any(column in ix["column_names"] and ix.get("unique") for ix in inspector.get_indexes(table))
        constrained = any(column in uc["column_names"] for uc in inspector.get_unique_constraints(table))
        if not (indexed or constrained):
            with db.engine.begin() as connection:
                connection.execute(text(f"CREATE UNIQUE INDEX {index_name} ON {table} ({column})"))
            log.info("database updated: added unique index %s", index_name)