from django.core.exceptions import PermissionDenied
from django.db.models import Q

from modules.accounts.roles import role_names
from modules.academics.models import Enrollment, TeachingAssignment
from .models import Material


def require_role(user):
    if not {"teacher", "student"} & role_names(user):
        raise PermissionDenied


def teaching_assignments(user):
    if "teacher" not in role_names(user):
        return TeachingAssignment.objects.none()
    return TeachingAssignment.objects.filter(teacher=user, is_active=True)


def scoped_assignments(user):
    roles = role_names(user)
    scope = Q(pk__in=[])
    if "teacher" in roles:
        scope |= Q(teacher=user)
    if "student" in roles:
        classes = Enrollment.objects.filter(student__user=user, is_active=True).values("class_group_id")
        scope |= Q(class_group_id__in=classes)
    return TeachingAssignment.objects.filter(scope, is_active=True)


def visible_materials(user):
    roles = role_names(user)
    scope = Q(pk__in=[])
    if "teacher" in roles:
        scope |= Q(teaching_assignment__teacher=user)
    if "student" in roles:
        classes = Enrollment.objects.filter(student__user=user, is_active=True).values("class_group_id")
        scope |= Q(status=Material.Status.PUBLISHED, teaching_assignment__class_group_id__in=classes)
    return Material.objects.filter(scope, teaching_assignment__is_active=True).select_related(
        "teaching_assignment__teacher", "teaching_assignment__class_group__academic_year",
        "teaching_assignment__subject", "teaching_assignment__semester", "attachment",
    )


def can_manage(user, material):
    assignment = material.teaching_assignment
    return "teacher" in role_names(user) and assignment.teacher_id == user.pk and assignment.is_active


def require_management(user, assignment):
    if "teacher" not in role_names(user) or assignment.teacher_id != user.pk or not assignment.is_active:
        raise PermissionDenied
