from django.core.exceptions import PermissionDenied
from django.db.models import Q
from modules.accounts.roles import role_names
from modules.academics.models import TeachingAssignment,Enrollment
from modules.materials.access import teaching_assignments,require_management
from .models import ReviewGrant,LearningPlan


def require_role(user):
    if not role_names(user)&{'teacher','student','curriculum'}:raise PermissionDenied


def review_assignments(user):
    if 'curriculum' not in role_names(user):return TeachingAssignment.objects.none()
    return TeachingAssignment.objects.filter(is_active=True,pk__in=ReviewGrant.objects.filter(user=user,is_active=True).values('teaching_assignment_id'))


def student_assignments(user):
    if 'student' not in role_names(user):return TeachingAssignment.objects.none()
    return TeachingAssignment.objects.filter(is_active=True,class_group_id__in=Enrollment.objects.filter(student__user=user,is_active=True).values('class_group_id'))


def rooms(user,mode=None):
    base=TeachingAssignment.objects.filter(is_active=True)
    if mode=='teacher':base=base.filter(pk__in=teaching_assignments(user))
    elif mode=='curriculum':base=base.filter(pk__in=review_assignments(user))
    elif mode=='student':base=base.filter(pk__in=student_assignments(user),learning_plan__status='published')
    else:base=base.filter(Q(pk__in=teaching_assignments(user))|Q(pk__in=review_assignments(user))|
        Q(pk__in=student_assignments(user),learning_plan__status='published'))
    return base.select_related('teacher','class_group__academic_year','subject','semester','learning_plan').order_by('class_group__academic_year__name','class_group__name','subject__name','pk')


def can_manage(user,room):return teaching_assignments(user).filter(pk=room.pk).exists()
def can_review(user,room):return review_assignments(user).filter(pk=room.pk).exists()


def require_report(user,room):
    if not (can_manage(user,room) or can_review(user,room)):raise PermissionDenied
