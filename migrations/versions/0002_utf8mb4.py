"""utf8mb4 for all tables

Revision ID: 0002
Revises: 0001
"""
import logging

import sqlalchemy as sa
from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

log = logging.getLogger("veriflow.database")

# Tables whose default, or any text column, is not utf8mb4
NOT_UTF8MB4 = sa.text("""
    SELECT TABLE_NAME FROM information_schema.TABLES
     WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'
       AND TABLE_COLLATION NOT LIKE 'utf8mb4%'
    UNION
    SELECT TABLE_NAME FROM information_schema.COLUMNS
     WHERE TABLE_SCHEMA = DATABASE() AND CHARACTER_SET_NAME <> 'utf8mb4'
""")


def upgrade():
    connection = op.get_bind()
    if connection.dialect.name != "mysql":
        return
    for table in connection.execute(NOT_UTF8MB4).scalars().all():
        log.warning("converting table %s to utf8mb4", table)
        op.execute(f"ALTER TABLE `{table}` CONVERT TO CHARACTER SET utf8mb4")


def downgrade():
    pass  # going back could destroy characters already stored
