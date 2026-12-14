from django.core.exceptions import PermissionDenied
from django.db.models import Q
from modules.accounts.roles import role_names
from modules.academics.models import Enrollment
from modules.materials.access import can_manage, require_management, require_role, teaching_assignments
from .models import Task


def visible_tasks(user):
    roles = role_names(user)
    scope = Q(pk__in=[])
    if "teacher" in roles:
        scope |= Q(teaching_assignment__teacher=user)
    if "student" in roles:
        classes = Enrollment.objects.filter(student__user=user, is_active=True).values("class_group_id")
        scope |= Q(status__in=[Task.Status.PUBLISHED, Task.Status.ARCHIVED], teaching_assignment__class_group_id__in=classes)
    return Task.objects.filter(scope, teaching_assignment__is_active=True).select_related(
        "teaching_assignment__class_group", "teaching_assignment__subject", "teaching_assignment__semester", "teaching_assignment__teacher", "attachment")


def require_student(user, task):
    if "student" not in role_names(user) or not task.teaching_assignment.is_active or not Enrollment.objects.filter(
        student__user=user, class_group_id=task.teaching_assignment.class_group_id, is_active=True).exists():
        raise PermissionDenied
