"""revoke anon default privileges

Revision ID: 20261224_0002
Revises: 20261224_0001
Create Date: 2026-12-24 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261224_0002"
down_revision: Union[str, Sequence[str], None] = "20261224_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Revoke unsafe anon/PUBLIC default privileges for future objects in public and private."""
    op.execute(
        """
        DO $$
        DECLARE
            target_role text;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                RETURN;
            END IF;

            -- Revoke schema usage on private from PUBLIC and anon.
            IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'private') THEN
                REVOKE ALL ON SCHEMA private FROM PUBLIC;
                REVOKE ALL ON SCHEMA private FROM anon;
            END IF;

            -- Revoke anon access from any existing sequences or functions in public.
            REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM anon;
            REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM anon;

            -- Harden default privileges for current migration owner, postgres (if present),
            -- and any role that currently defines default ACLs in public.
            FOR target_role IN
                SELECT DISTINCT rol
                FROM (
                    SELECT current_user::text AS rol
                    UNION
                    SELECT 'postgres'::text AS rol
                    WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'postgres')
                    UNION
                    SELECT r.rolname::text AS rol
                    FROM pg_default_acl d
                    JOIN pg_roles r ON r.oid = d.defaclrole
                    JOIN pg_namespace n ON n.oid = d.defaclnamespace
                    WHERE n.nspname = 'public'
                ) roles
            LOOP
                BEGIN
                    -- Revoke unsafe defaults from anon (tables, sequences, functions).
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON TABLES FROM anon',
                        target_role
                    );
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon',
                        target_role
                    );
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM anon',
                        target_role
                    );
                    -- PostgreSQL grants EXECUTE on new functions to PUBLIC via the GLOBAL (schema-less)
                    -- default privilege, so revoking only IN SCHEMA public does NOT stop PUBLIC/anon
                    -- from inheriting EXECUTE on newly created functions.
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES FOR ROLE %I REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC',
                        target_role
                    );
                    EXECUTE format(
                        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC',
                        target_role
                    );

                    -- Explicitly preserve required service_role and authenticated defaults when those roles exist.
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                        EXECUTE format(
                            'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT ALL ON TABLES TO service_role',
                            target_role
                        );
                        EXECUTE format(
                            'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role',
                            target_role
                        );
                        EXECUTE format(
                            'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO service_role',
                            target_role
                        );
                    END IF;

                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                        EXECUTE format(
                            'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO authenticated',
                            target_role
                        );
                    END IF;
                EXCEPTION WHEN insufficient_privilege THEN
                    RAISE NOTICE 'Skipping default privilege alteration for role % due to insufficient privileges', target_role;
                END;
            END LOOP;

            -- Also ensure future objects created in private never grant PUBLIC/anon access.
            IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'private') THEN
                FOR target_role IN
                    SELECT DISTINCT rol
                    FROM (
                        SELECT current_user::text AS rol
                        UNION
                        SELECT 'postgres'::text AS rol
                        WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'postgres')
                    ) roles
                LOOP
                    BEGIN
                        EXECUTE format(
                            'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA private REVOKE ALL ON TABLES FROM PUBLIC, anon',
                            target_role
                        );
                        EXECUTE format(
                            'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA private REVOKE ALL ON SEQUENCES FROM PUBLIC, anon',
                            target_role
                        );
                        EXECUTE format(
                            'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA private REVOKE ALL ON FUNCTIONS FROM PUBLIC, anon',
                            target_role
                        );
                    EXCEPTION WHEN insufficient_privilege THEN
                        RAISE NOTICE 'Skipping private default privilege alteration for role % due to insufficient privileges', target_role;
                    END;
                END LOOP;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Intentionally do not restore unsafe anon/PUBLIC default privileges on downgrade."""
    op.execute(
        """
        DO $$
        BEGIN
            RAISE NOTICE 'Downgrade of 20261224_0002 intentionally keeps anon/PUBLIC default privileges revoked for safety.';
        END $$;
        """
    )
