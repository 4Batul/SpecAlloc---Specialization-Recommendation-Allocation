"""Role-Based Access Control (Feature 6).

Principles: least privilege and default deny. Every service function calls
`require_permission` first, so protection never depends on the UI hiding a
menu item. Actions marked "own" also get an object-level check: the record
requested must belong to the logged-in student.
"""
from typing import Optional

from . import audit


class PermissionDenied(Exception):
    pass


S, F, A = "student", "faculty", "admin"

PERMISSIONS = {
    "auth.password_change":    {S, F, A},
    "profile.edit_own":        {S},
    "marks.write":             {F},
    "academic.view_own":       {S},
    "academic.view_all":       {F, A},
    "preferences.submit":      {S},
    "specializations.manage":  {A},
    "allocation.run":          {A},
    "allocation.view_own":     {S},
    "allocation.view_all":     {F, A},
    "analytics.view":          {F, A},
    "users.manage":            {A},
    "audit.view":              {A},
}

# Human-readable matrix for the UI / report (mirrors the proposal table).
MATRIX_ROWS = [
    ("Register, log in, change own password", "auth.password_change"),
    ("Edit own personal details, skills, interests", "profile.edit_own"),
    ("Enter or update marks and CGPA", "marks.write"),
    ("View marks, recommendation, explanation, cluster (own)", "academic.view_own"),
    ("View marks, recommendation, explanation, cluster (all)", "academic.view_all"),
    ("Submit or change ranked preferences", "preferences.submit"),
    ("Manage specializations, seats, eligibility rules", "specializations.manage"),
    ("Run allocation and make allocation changes", "allocation.run"),
    ("View allocation result (own)", "allocation.view_own"),
    ("View allocation results (all)", "allocation.view_all"),
    ("View analytics and reports", "analytics.view"),
    ("Create, deactivate or unlock user accounts", "users.manage"),
    ("View audit logs", "audit.view"),
]


def can(role: Optional[str], action: str) -> bool:
    return role in PERMISSIONS.get(action, set())  # unknown action -> deny


def require_permission(actor: Optional[dict], action: str,
                      target_student_id: Optional[str] = None) -> None:
    """Raise PermissionDenied (and audit it) unless `actor` may perform `action`.

    For "*_own" actions a target student id must be given and must equal the
    actor's own id (object-level check).
    """
    if not actor or not actor.get("user_id"):
        audit.log_event(audit.ACCESS_DENIED, outcome=audit.FAILURE,
                        details=f"unauthenticated attempt: {action}")
        raise PermissionDenied("Please log in first.")

    role = actor.get("role")
    if not can(role, action):
        audit.log_actor(actor, audit.ACCESS_DENIED, target=target_student_id,
                        outcome=audit.FAILURE, details=f"action={action}")
        raise PermissionDenied("You do not have permission to perform this action.")

    if action.endswith("_own"):
        if target_student_id is None or target_student_id != actor["user_id"]:
            audit.log_actor(actor, audit.ACCESS_DENIED, target=target_student_id,
                            outcome=audit.FAILURE, details=f"action={action} other-record")
            raise PermissionDenied("You can only access your own record.")


def require_student_data_access(actor: dict, student_id: str) -> None:
    """Students may read only their own academic data; faculty/admin read all."""
    if actor and actor.get("role") == S:
        require_permission(actor, "academic.view_own", student_id)
    else:
        require_permission(actor, "academic.view_all", student_id)
