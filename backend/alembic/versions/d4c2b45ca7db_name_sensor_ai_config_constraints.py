"""name sensor ai config constraints

Revision ID: d4c2b45ca7db
Revises: e35fae4e7e30
Create Date: 2026-08-24 02:02:25.383155
"""

from typing import Sequence, Union

from alembic import op


revision: str = "d4c2b45ca7db"
down_revision: Union[str, Sequence[str], None] = "e35fae4e7e30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Give Sensor AI configuration constraints explicit names."""

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'sensor_ai_configs_sensor_id_key'
            )
            AND NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'uq_sensor_ai_configs_sensor_id'
            ) THEN
                ALTER TABLE sensor_ai_configs
                RENAME CONSTRAINT sensor_ai_configs_sensor_id_key
                TO uq_sensor_ai_configs_sensor_id;
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'sensor_ai_configs_sensor_id_fkey'
            )
            AND NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'fk_sensor_ai_configs_sensor_id'
            ) THEN
                ALTER TABLE sensor_ai_configs
                RENAME CONSTRAINT sensor_ai_configs_sensor_id_fkey
                TO fk_sensor_ai_configs_sensor_id;
            END IF;
        END;
        $$;
        """
    )


def downgrade() -> None:
    """Restore PostgreSQL-generated constraint names."""

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'uq_sensor_ai_configs_sensor_id'
            )
            AND NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'sensor_ai_configs_sensor_id_key'
            ) THEN
                ALTER TABLE sensor_ai_configs
                RENAME CONSTRAINT uq_sensor_ai_configs_sensor_id
                TO sensor_ai_configs_sensor_id_key;
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'fk_sensor_ai_configs_sensor_id'
            )
            AND NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'sensor_ai_configs'::regclass
                  AND conname = 'sensor_ai_configs_sensor_id_fkey'
            ) THEN
                ALTER TABLE sensor_ai_configs
                RENAME CONSTRAINT fk_sensor_ai_configs_sensor_id
                TO sensor_ai_configs_sensor_id_fkey;
            END IF;
        END;
        $$;
        """
    )
