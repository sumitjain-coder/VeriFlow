"""
DATABASE SETUP
---------------
This creates the single shared "db" object that our models.py file
and app.py will both use. Keeping this separate avoids a common
Flask/SQLAlchemy tangle called "circular imports."
"""

import logging

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import inspect, text

db = SQLAlchemy()
log = logging.getLogger("veriflow.database")


# Columns added after a table was first created. db.create_all() builds NEW tables
# but never changes existing ones, so older databases get these added here.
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


def ensure_schema():
    """
    Brings an OLDER database up to date. Safe to run on every start: it only
    changes what is missing. Real projects use a migration tool (Alembic /
    Flask-Migrate) for this; Phase 11 replaces this helper with one.
    Call inside an app context.
    """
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