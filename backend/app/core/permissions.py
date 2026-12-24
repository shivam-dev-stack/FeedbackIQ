from enum import StrEnum


class OrgRole(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    ANALYST = "analyst"
    VIEWER = "viewer"


ALL_ROLES: frozenset[OrgRole] = frozenset(OrgRole)
ASSIGNABLE_ROLES: frozenset[OrgRole] = frozenset({OrgRole.ADMIN, OrgRole.ANALYST, OrgRole.VIEWER})
ADMIN_ASSIGNABLE_ROLES: frozenset[OrgRole] = frozenset({OrgRole.ANALYST, OrgRole.VIEWER})

PROJECT_READ_ROLES: frozenset[OrgRole] = ALL_ROLES
PROJECT_WRITE_ROLES: frozenset[OrgRole] = frozenset({OrgRole.OWNER, OrgRole.ADMIN})

ORG_READ_ROLES: frozenset[OrgRole] = ALL_ROLES
ORG_UPDATE_ROLES: frozenset[OrgRole] = frozenset({OrgRole.OWNER, OrgRole.ADMIN})
MEMBER_MANAGE_ROLES: frozenset[OrgRole] = frozenset({OrgRole.OWNER, OrgRole.ADMIN})

DOCUMENT_WRITE_ROLES: frozenset[OrgRole] = frozenset(
    {OrgRole.OWNER, OrgRole.ADMIN, OrgRole.ANALYST}
)
DOCUMENT_DELETE_ROLES: frozenset[OrgRole] = frozenset({OrgRole.OWNER, OrgRole.ADMIN})


def can_assign_role(actor_role: OrgRole, target_role: OrgRole) -> bool:
    """Owners may assign admin/analyst/viewer; admins may assign only analyst/viewer."""
    if actor_role == OrgRole.OWNER:
        return target_role in ASSIGNABLE_ROLES
    if actor_role == OrgRole.ADMIN:
        return target_role in ADMIN_ASSIGNABLE_ROLES
    return False


def can_manage_member(actor_role: OrgRole, current_member_role: OrgRole) -> bool:
    """Owners may modify/remove non-owners; admins may modify/remove only analysts/viewers."""
    if current_member_role == OrgRole.OWNER:
        return False
    if actor_role == OrgRole.OWNER:
        return True
    if actor_role == OrgRole.ADMIN:
        return current_member_role in ADMIN_ASSIGNABLE_ROLES
    return False
