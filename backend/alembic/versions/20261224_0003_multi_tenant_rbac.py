"""multi tenant rbac roles and rls

Revision ID: 20261224_0003
Revises: 20261224_0002
Create Date: 2026-12-24 19:40:00.000000

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261224_0003"
down_revision: Union[str, Sequence[str], None] = "20261224_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Expand organization_members roles to owner/admin/analyst/viewer and update RLS policies."""
    op.execute(
        """
        ALTER TABLE public.organization_members
            DROP CONSTRAINT IF EXISTS organization_members_role_check;
        ALTER TABLE public.organization_members
            ADD CONSTRAINT organization_members_role_check
            CHECK ((role)::text = ANY (ARRAY['owner'::text, 'admin'::text, 'analyst'::text, 'viewer'::text]));
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'auth' AND p.proname = 'uid'
            ) AND EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'authenticated'
            ) THEN
                EXECUTE $fn$
                    CREATE OR REPLACE FUNCTION private.has_org_role(org_id uuid, allowed_roles text[])
                    RETURNS boolean
                    LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $body$
                        SELECT EXISTS (
                            SELECT 1
                            FROM public.organization_members om
                            JOIN public.users u ON u.id = om.user_id
                            WHERE om.organization_id = org_id
                              AND (om.role)::text = ANY (allowed_roles)
                              AND u.auth_user_id = (SELECT auth.uid())
                        );
                    $body$;
                $fn$;

                EXECUTE $fn$
                    CREATE OR REPLACE FUNCTION private.is_org_admin_or_owner(org_id uuid)
                    RETURNS boolean
                    LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $body$
                        SELECT private.has_org_role(org_id, ARRAY['owner'::text, 'admin'::text]);
                    $body$;
                $fn$;

                EXECUTE $fn$
                    CREATE OR REPLACE FUNCTION private.current_app_user_id()
                    RETURNS uuid
                    LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO '' AS $body$
                        SELECT u.id
                        FROM public.users u
                        WHERE u.auth_user_id = (SELECT auth.uid())
                        LIMIT 1;
                    $body$;
                $fn$;

                REVOKE ALL ON FUNCTION private.has_org_role(uuid, text[]) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION private.has_org_role(uuid, text[]) TO authenticated;
                REVOKE ALL ON FUNCTION private.is_org_admin_or_owner(uuid) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION private.is_org_admin_or_owner(uuid) TO authenticated;
                REVOKE ALL ON FUNCTION private.current_app_user_id() FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION private.current_app_user_id() TO authenticated;

                -- Users: every authenticated user can read their own profile and profiles in shared orgs.
                DROP POLICY IF EXISTS "Users can view their own profile" ON public.users;
                CREATE POLICY "Users can view their own profile" ON public.users
                    FOR SELECT TO authenticated
                    USING (auth_user_id = (SELECT auth.uid()));

                DROP POLICY IF EXISTS "Owners can view organization users" ON public.users;
                DROP POLICY IF EXISTS "Members can view organization users" ON public.users;
                CREATE POLICY "Members can view organization users" ON public.users
                    FOR SELECT TO authenticated
                    USING (
                        EXISTS (
                            SELECT 1
                            FROM public.organization_members om
                            WHERE om.user_id = users.id
                              AND (SELECT private.is_org_member(om.organization_id))
                        )
                    );

                -- Organization members: any member can view members in their org.
                DROP POLICY IF EXISTS "Owners can view organization members" ON public.organization_members;
                DROP POLICY IF EXISTS "Members can view organization members" ON public.organization_members;
                CREATE POLICY "Members can view organization members" ON public.organization_members
                    FOR SELECT TO authenticated
                    USING ((SELECT private.is_org_member(organization_members.organization_id)));

                -- Owners can manage admin/analyst/viewer; admins can manage only analyst/viewer.
                DROP POLICY IF EXISTS "Owners can add organization members" ON public.organization_members;
                DROP POLICY IF EXISTS "Admins and owners can add organization members" ON public.organization_members;
                CREATE POLICY "Admins and owners can add organization members" ON public.organization_members
                    FOR INSERT TO authenticated
                    WITH CHECK (
                        (
                            (SELECT private.is_org_owner(organization_members.organization_id))
                            AND role IN ('admin', 'analyst', 'viewer')
                        )
                        OR (
                            (SELECT private.has_org_role(organization_members.organization_id, ARRAY['admin'::text]))
                            AND role IN ('analyst', 'viewer')
                        )
                    );

                DROP POLICY IF EXISTS "Owners can update organization members" ON public.organization_members;
                DROP POLICY IF EXISTS "Admins and owners can update organization members" ON public.organization_members;
                CREATE POLICY "Admins and owners can update organization members" ON public.organization_members
                    FOR UPDATE TO authenticated
                    USING (
                        (
                            (SELECT private.is_org_owner(organization_members.organization_id))
                            AND role <> 'owner'
                        )
                        OR (
                            (SELECT private.has_org_role(organization_members.organization_id, ARRAY['admin'::text]))
                            AND role IN ('analyst', 'viewer')
                        )
                    )
                    WITH CHECK (
                        (
                            (SELECT private.is_org_owner(organization_members.organization_id))
                            AND role IN ('admin', 'analyst', 'viewer')
                        )
                        OR (
                            (SELECT private.has_org_role(organization_members.organization_id, ARRAY['admin'::text]))
                            AND role IN ('analyst', 'viewer')
                        )
                    );

                DROP POLICY IF EXISTS "Owners can remove organization members" ON public.organization_members;
                DROP POLICY IF EXISTS "Admins and owners can remove organization members" ON public.organization_members;
                CREATE POLICY "Admins and owners can remove organization members" ON public.organization_members
                    FOR DELETE TO authenticated
                    USING (
                        (
                            (SELECT private.is_org_owner(organization_members.organization_id))
                            AND role <> 'owner'
                        )
                        OR (
                            (SELECT private.has_org_role(organization_members.organization_id, ARRAY['admin'::text]))
                            AND role IN ('analyst', 'viewer')
                        )
                        OR (
                            role <> 'owner'
                            AND user_id = (SELECT private.current_app_user_id())
                        )
                    );

                -- Organizations: owner and admin can update.
                DROP POLICY IF EXISTS "Owners can update their organization" ON public.organizations;
                DROP POLICY IF EXISTS "Admins and owners can update their organization" ON public.organizations;
                CREATE POLICY "Admins and owners can update their organization" ON public.organizations
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(organizations.id)))
                    WITH CHECK ((SELECT private.is_org_admin_or_owner(organizations.id)));

                -- Projects: owner and admin can create/update/delete.
                DROP POLICY IF EXISTS "Owners can create projects" ON public.projects;
                DROP POLICY IF EXISTS "Admins and owners can create projects" ON public.projects;
                CREATE POLICY "Admins and owners can create projects" ON public.projects
                    FOR INSERT TO authenticated
                    WITH CHECK ((SELECT private.is_org_admin_or_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Owners can update projects" ON public.projects;
                DROP POLICY IF EXISTS "Admins and owners can update projects" ON public.projects;
                CREATE POLICY "Admins and owners can update projects" ON public.projects
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(projects.organization_id)))
                    WITH CHECK ((SELECT private.is_org_admin_or_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Owners can delete projects" ON public.projects;
                DROP POLICY IF EXISTS "Admins and owners can delete projects" ON public.projects;
                CREATE POLICY "Admins and owners can delete projects" ON public.projects
                    FOR DELETE TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner(projects.organization_id)));

                -- Documents: owner, admin, analyst can create/update; owner/admin can delete.
                DROP POLICY IF EXISTS "Owners can create documents" ON public.documents;
                DROP POLICY IF EXISTS "Writers can create documents" ON public.documents;
                CREATE POLICY "Writers can create documents" ON public.documents
                    FOR INSERT TO authenticated
                    WITH CHECK ((SELECT private.has_org_role((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id), ARRAY['owner'::text, 'admin'::text, 'analyst'::text])));

                DROP POLICY IF EXISTS "Owners can update documents" ON public.documents;
                DROP POLICY IF EXISTS "Writers can update documents" ON public.documents;
                CREATE POLICY "Writers can update documents" ON public.documents
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.has_org_role((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id), ARRAY['owner'::text, 'admin'::text, 'analyst'::text])))
                    WITH CHECK ((SELECT private.has_org_role((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id), ARRAY['owner'::text, 'admin'::text, 'analyst'::text])));

                DROP POLICY IF EXISTS "Owners can delete documents" ON public.documents;
                DROP POLICY IF EXISTS "Admins and owners can delete documents" ON public.documents;
                CREATE POLICY "Admins and owners can delete documents" ON public.documents
                    FOR DELETE TO authenticated
                    USING ((SELECT private.is_org_admin_or_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))));

                -- Recommendations: owner, admin, analyst can update status.
                DROP POLICY IF EXISTS "Owners can update recommendations" ON public.recommendations;
                DROP POLICY IF EXISTS "Writers can update recommendations" ON public.recommendations;
                CREATE POLICY "Writers can update recommendations" ON public.recommendations
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.has_org_role((SELECT p.organization_id FROM public.projects p WHERE p.id = recommendations.project_id), ARRAY['owner'::text, 'admin'::text, 'analyst'::text])))
                    WITH CHECK ((SELECT private.has_org_role((SELECT p.organization_id FROM public.projects p WHERE p.id = recommendations.project_id), ARRAY['owner'::text, 'admin'::text, 'analyst'::text])));
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    """Revert RBAC RLS policies and role check constraint back to owner-only baseline."""
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'auth' AND p.proname = 'uid'
            ) AND EXISTS (
                SELECT 1 FROM pg_roles WHERE rolname = 'authenticated'
            ) THEN
                DROP POLICY IF EXISTS "Users can view their own profile" ON public.users;
                DROP POLICY IF EXISTS "Members can view organization users" ON public.users;
                CREATE POLICY "Owners can view organization users" ON public.users
                    FOR SELECT TO authenticated
                    USING ((EXISTS (SELECT 1 FROM public.organization_members om WHERE om.user_id = users.id AND (SELECT private.is_org_owner(om.organization_id)))));

                DROP POLICY IF EXISTS "Members can view organization members" ON public.organization_members;
                CREATE POLICY "Owners can view organization members" ON public.organization_members
                    FOR SELECT TO authenticated
                    USING ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can add organization members" ON public.organization_members;
                CREATE POLICY "Owners can add organization members" ON public.organization_members
                    FOR INSERT TO authenticated
                    WITH CHECK ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can update organization members" ON public.organization_members;
                CREATE POLICY "Owners can update organization members" ON public.organization_members
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.is_org_owner(organization_members.organization_id)))
                    WITH CHECK ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can remove organization members" ON public.organization_members;
                CREATE POLICY "Owners can remove organization members" ON public.organization_members
                    FOR DELETE TO authenticated
                    USING ((SELECT private.is_org_owner(organization_members.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can update their organization" ON public.organizations;
                CREATE POLICY "Owners can update their organization" ON public.organizations
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.is_org_owner(organizations.id)))
                    WITH CHECK ((SELECT private.is_org_owner(organizations.id)));

                DROP POLICY IF EXISTS "Admins and owners can create projects" ON public.projects;
                CREATE POLICY "Owners can create projects" ON public.projects
                    FOR INSERT TO authenticated
                    WITH CHECK ((SELECT private.is_org_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can update projects" ON public.projects;
                CREATE POLICY "Owners can update projects" ON public.projects
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.is_org_owner(projects.organization_id)))
                    WITH CHECK ((SELECT private.is_org_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Admins and owners can delete projects" ON public.projects;
                CREATE POLICY "Owners can delete projects" ON public.projects
                    FOR DELETE TO authenticated
                    USING ((SELECT private.is_org_owner(projects.organization_id)));

                DROP POLICY IF EXISTS "Writers can create documents" ON public.documents;
                CREATE POLICY "Owners can create documents" ON public.documents
                    FOR INSERT TO authenticated
                    WITH CHECK ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))));

                DROP POLICY IF EXISTS "Writers can update documents" ON public.documents;
                CREATE POLICY "Owners can update documents" ON public.documents
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))))
                    WITH CHECK ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))));

                DROP POLICY IF EXISTS "Admins and owners can delete documents" ON public.documents;
                CREATE POLICY "Owners can delete documents" ON public.documents
                    FOR DELETE TO authenticated
                    USING ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = documents.project_id))));

                DROP POLICY IF EXISTS "Writers can update recommendations" ON public.recommendations;
                CREATE POLICY "Owners can update recommendations" ON public.recommendations
                    FOR UPDATE TO authenticated
                    USING ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = recommendations.project_id))))
                    WITH CHECK ((SELECT private.is_org_owner((SELECT p.organization_id FROM public.projects p WHERE p.id = recommendations.project_id))));

                DROP FUNCTION IF EXISTS private.current_app_user_id();
                DROP FUNCTION IF EXISTS private.is_org_admin_or_owner(uuid);
                DROP FUNCTION IF EXISTS private.has_org_role(uuid, text[]);
            END IF;
        END $$;
        """
    )

    op.execute(
        """
        ALTER TABLE public.organization_members
            DROP CONSTRAINT IF EXISTS organization_members_role_check;
        ALTER TABLE public.organization_members
            ADD CONSTRAINT organization_members_role_check
            CHECK ((role)::text = 'owner'::text);
        """
    )
